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

## `Nom du projet` : l'icône de la page projet, puis son titre

Le picto d'un projet est **celui de sa page projet**, choisi par Benjamin. Il ne
touche pas l'icône des plans. Le tableau se groupe sur ce texte exact : une
session le **recopie des plans de même URL `Projet`**, picto compris, sinon un
second groupe s'ouvre.

Une icône **personnalisée** (image) ne s'affiche pas dans ce texte : mettre
l'emoji standard à la place, 🦉 pour Hermes et 💼 pour auto-candidature.

Premier plan d'un projet : lire l'icône de la page projet. Sans icône, l'agent
choisit un picto et le dit à Benjamin en une ligne.
