# esphome-midea-ir-tap

> Version française de courtoisie — la [version anglaise](README.md) fait référence et
> peut être plus à jour.

Contrôle local d'une thermopompe murale fabriquée par Midea avec un ESP32 et ESPHome —
en se branchant sur le **signal IR démodulé** du lien interne entre la carte d'affichage
et la carte de contrôle. Pas de cloud, pas de port dongle Wi-Fi requis, ~15 $ de pièces.
Protocole complètement rétro-conçu, avec la méthodologie pour refaire le travail sur
votre propre unité.

> **Testé sur :** Lennox MWMB012S4 / MPB012S4S (fabrication Midea, cartes 2014/2017)
>
> **Probablement compatible :** les autres unités murales fabriquées par Midea —
> Carrier, Pioneer, Senville, Comfee, Mr. Cool, Bosch, Danby, Klimaire, ACiQ, Della,
> Cooper&Hunter, unités de marque Midea.
>
> ⚠️ *« Probablement » veut dire non testé. Si vous essayez sur une autre unité,
> [ouvrez une issue](../../issues) et rapportez le résultat — succès ou échec.*

## ⚠️ Sécurité

Le boîtier de l'unité intérieure contient du **115 V**. Coupez le disjoncteur avant
d'ouvrir quoi que ce soit. Cette modification annule votre garantie. Tout ce qui suit a
fonctionné sur **mon** unité; la vôtre peut différer. À vos risques.

## Ce que c'est

- **Contrôle 100 % local** dans Home Assistant : mode, consigne, ventilation, swing,
  turbo, afficheur, silence — plus la synchronisation d'état quand quelqu'un utilise la
  télécommande physique.
- **Aucun matériel spécial** : un ESP32 DevKit, deux résistances, une rallonge. Cette
  unité n'a pas de port dongle USB et son bus de contrôleur filaire est mort
  ([documenté](docs/what-does-not-work.md)) — cette dérivation est la voie qui marche.
- **Une méthode générique** : la boîte à outils de découverte et la
  [méthodologie](docs/methodology.md) s'appliquent à n'importe quelle marque.

## Comment ça marche

La carte d'affichage contient le récepteur IR. Quand on appuie sur la télécommande, elle
décode la rafale 38 kHz et retransmet la **trame démodulée** à la carte de contrôle par
un câble de 5 fils (connecteur CN301). Autrement dit : **de l'infrarouge sur un fil.**
ESPHome le lit et l'écrit avec `remote_receiver` / `remote_transmitter` — sans LED IR,
sans ligne de vue, et dans les deux directions sur un seul point de dérivation.

| Signal | Valeur |
|---|---|
| Trames | 6 octets, MSB en premier, répétées 2-3× par appui |
| En-tête | ~4500 µs espace + ~4400 µs marque |
| Bits | marque ~470 µs = 0 · marque ~1550 µs = 1 (l'info est dans la **marque**) |
| Checksum | Midea standard (complément à deux sur octets à bits inversés) |

Spécification complète avec trames réelles : [docs/protocol.md](docs/protocol.md)
(en anglais).

## Démarrage rapide

1. Lire [docs/wiring.md](docs/wiring.md) — y compris la section sécurité.
2. Pièces : ESP32 DevKit v1 · résistance 10 kΩ · résistance 220 Ω · rallonge JST PH 2.0
   à 5 broches (~15 $ au total).
3. Dériver le lien inter-cartes à travers la rallonge — trois fils :
   `REC —10 kΩ→ GPIO16`, `REC —220 Ω→ GPIO17`, `GND → GND`. Rien n'est coupé.

   ![Schéma de câblage](docs/images/wiring.svg)

4. `cp esphome/secrets.yaml.example esphome/secrets.yaml`, puis le remplir.
5. Ajuster le bloc `substitutions:` de [esphome/heat-pump.yaml](esphome/heat-pump.yaml)
   (nom, entité de température de la pièce), puis `esphome run esphome/heat-pump.yaml`.
6. Suivre la [liste de vérification](docs/wiring.md#post-install-verification) — en
   commençant par le test du doigt.

Vous obtenez une entité `climate` (mode, consigne, ventilation), des boutons (swing,
turbo, afficheur, volet, silence) et des capteurs de diagnostic (dernière trame décodée,
dernière commande, température Follow Me, signal Wi-Fi). Quand quelqu'un utilise la
télécommande physique, le décodeur garde HA synchronisé.

## Matériel

**Développé et testé sur un ESP32 DevKit v1** (ESP-WROOM-32) avec **ESPHome 2026.6.2**.

Devrait aussi fonctionner sur ESP32-S2/S3/C6 avec `framework: esp-idf` et des GPIO
réassignés — **non testé**. L'outil de découverte (`01-transition-analyzer.yaml`) utilise
des API Arduino; pour les cibles IDF, utilisez la
[variante IDF](esphome/01-transition-analyzer-idf.yaml) (compile pour C6, jamais
exécutée sur une vraie carte).

**Déconseillé :** ESP32-C2 et ESP32-C61 (pas de RMT matériel), ESP8266.

Détails par carte : [docs/wiring.md](docs/wiring.md#hardware-compatibility-esp-boards).

## Si votre unité diffère

Vous n'aurez probablement pas mes trames — mais vous pouvez refaire le travail en un
après-midi. La boîte à outils, dans l'ordre d'utilisation :

| Outil | Rôle |
|---|---|
| [docs/methodology.md](docs/methodology.md) | La carte : 9 étapes de « connecteur inconnu » à « protocole validé », avec les 5 erreurs à éviter |
| [esphome/01-transition-analyzer.yaml](esphome/01-transition-analyzer.yaml) | L'ESP32 en mini-analyseur logique ([variante IDF](esphome/01-transition-analyzer-idf.yaml)) |
| [esphome/02-raw-dump.yaml](esphome/02-raw-dump.yaml) | Dumps bruts `remote_receiver`, premier passage des décodeurs connus |
| [esphome/03-decoder-template.yaml](esphome/03-decoder-template.yaml) | Décodeur paramétrable — vos timings en substitutions |
| [esphome/04-protocol-lab.yaml](esphome/04-protocol-lab.yaml) | Émettre des trames arbitraires depuis HA et les entendre décodées en retour — validation et sondage du protocole |
| [tools/analyze_captures.py](tools/analyze_captures.py) | Captures collées → clusters de durées, hypothèse d'encodage, seuil de bit, deux ordres de bits, batterie de checksums |
| [tools/decode_frame.py](tools/decode_frame.py) | Décoder/encoder/vérifier les trames de ce protocole (`--selftest` = corpus de 62 trames) |

## Carte du dépôt

| Doc | Contenu |
|---|---|
| [docs/protocol.md](docs/protocol.md) | Le protocole décodé : tous les champs, checksum, 60+ trames vérifiées |
| [docs/methodology.md](docs/methodology.md) | ⭐ Comment rétro-concevoir votre propre unité |
| [docs/wiring.md](docs/wiring.md) | Pièces, broches, résistances, procédure, compatibilité des cartes |
| [docs/finding-the-bus.md](docs/finding-the-bus.md) | Quel connecteur choisir, et le test de vie en 10 minutes |
| [docs/what-does-not-work.md](docs/what-does-not-work.md) | **À lire si votre carte a un connecteur `X Y E`** — 10 minutes de vérification au lieu d'une journée perdue |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Symptômes → causes → correctifs, tous réellement rencontrés |

## État et questions ouvertes

En service quotidien sur une unité depuis août 2026. **Toutes les questions de
protocole sont résolues** : la trame d'état est entièrement cartographiée, les deux
dialectes du fil sont mesurés, et l'injection Follow Me est validée de bout en bout
(l'unité régule sur une température transmise — compresseur arrêté puis redémarré à la
demande pendant la session de validation). Les issues fermées ([#1](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/1),
[#2](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/2), [#3](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/3)) contiennent le dossier expérimental ; détails dans
[docs/protocol.md](docs/protocol.md#open-questions). Les rapports d'autres unités
restent bienvenus — cette partie-là ne ferme jamais.

## Crédits

- Le fil Home Assistant
  [« Midea A/C via local XYE »](https://community.home-assistant.io/t/midea-a-c-via-local-xye/857679)
- [HomeOps/ESPHome-Midea-XYE](https://github.com/HomeOps/ESPHome-Midea-XYE) et
  [codeberg.org/xye/xye](https://codeberg.org/xye/xye)
- Le composant [`midea_ir`](https://esphome.io/components/climate/climate_ir/#midea_ir)
  d'ESPHome (dudanov) — dont le format de trame s'est avéré être exactement le dialecte
  de ce fil

## Références

- Manuel d'installation Lennox **507545-06** (MLA/MPA/MPB et MWMA/MWMB)
- Manuel du contrôleur filaire Lennox **M0STAT64Q** — 507644-02 / 507644-03
- ESPHome : [`remote_receiver`](https://esphome.io/components/remote_receiver/),
  [`remote_transmitter`](https://esphome.io/components/remote_transmitter/),
  [`climate/midea_ir`](https://esphome.io/components/climate/climate_ir/#midea_ir)

## Licence

[MIT](LICENSE) — Copyright (c) 2026 David Lacroix
