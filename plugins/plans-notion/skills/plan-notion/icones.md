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
