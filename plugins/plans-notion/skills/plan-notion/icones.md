# L'icône d'une page de plan

Chaque page de la base `Plans Claude` porte une **icône emoji**, posée par le
paramètre `icon` de `create-pages` (ou `update-page`), à la création de la page.
Elle sert à repérer les plans d'un coup d'œil dans le tableau Notion.

Un plan (`[Plan] …`), un plan de suite compris, reçoit **l'émoticône la plus
adaptée à son sujet**, choisie à la rédaction : 🔍 pour une enquête, 🐛 pour un
bug, 🔐 pour la sécurité, par exemple. Règles :

- une seule émoticône, pas de drapeau ni de lettre ;
- un **plan de suite `#N+1` reprend l'icône du `#N`** : c'est le même sujet ;
- un plan existant n'est pas retouché pour y poser une icône : la règle vaut
  pour les pages créées à partir de maintenant.

## `Nom du projet` : le picto du projet, puis son titre

Le tableau se groupe sur ce texte exact. Une session le **recopie des plans de
même URL `Projet`**, picto compris : une variante ouvre un second groupe.

| Projet | Valeur de `Nom du projet` |
| --- | --- |
| Mes Skills | `🔧 Mes Skills` |
| Hermes | `🦉 Hermes` |
| Vahiny | `🌴 Vahiny` |
| auto-candidature | `💼 auto-candidature` |
| micro-trading | `📈 micro-trading` |
| Mariage | `💍 Mariage` |
| maVOD | `🎬 maVOD` |
| bolossabalos | `🏛 bolossabalos` |
| Dependabot | `🤖 Dependabot` |
| Finances | `💰 Finances` |
| Cours d’espagnol — Voyage en Amérique latine | `🗣️ Cours d’espagnol — Voyage en Amérique latine` |

Un projet absent du tableau : l'agent choisit un picto à la première page de plan
et le dit à Benjamin en une ligne.
