# Ce qui fait un bon test

Fichier **partagé**, lu par `executant` (section « Quand tu écris un
test ») et par `plan-notion` (chapitre `Exécution`,
puce **Preuve de fin** d'une étape de code, qui nomme le test et la panne). Comme `preuve-du-rouge.md`, il vit à un seul endroit
pour que les deux skills gardent leur taille : la règle ne se duplique pas,
elle se référence.

Sommaire :

- Pourquoi ce fichier
- 1. Nommer la panne
- 2. Attendu dérivé indépendamment du code
- 3. Pas de « change detector »
- 4. Pas d'assertion miroir
- 5. Tester le contrat, pas l'implémentation
- 6. Ni prose, ni compte, ni recopie
- 7. Un test par panne nommée
- 8. Ne contourne pas un garde-fou pour passer
- 9. Un faux objet répond comme la vraie dépendance

Il ne dit pas *comment* prouver qu'un test a mordu avant de le faire passer
(`preuve-du-rouge.md`) — il dit ce qui fait qu'un test, une fois rouge, vaut
la peine d'exister. **Le rouge ne suffit pas** : un test à assertion miroir
(règle 4) est rouge avant que le code n'existe et vert dès qu'il existe, sans
avoir jamais rien vérifié entre les deux. C'est exactement ce que traque la
catégorie « test qui ne teste rien » du relecteur (`agents/relecteur.md`).

## Pourquoi ce fichier

Neuf règles. Les quatre premières sont reprises de `writing-good-tests.md`
([obra/superpowers](https://github.com/obra/superpowers)) et resserrées à ce
qu'un exécutant peut vérifier lui-même avant de commiter le rouge ;
les cinq dernières (5 à 9) sont propres à ce plugin. Les règles 5 et 6 portent la
doctrine « tester le contrat » : ce qu'un test a le droit de regarder, et ce
qu'il n'a pas le droit de recopier. La règle 7 borne le **nombre** de tests, que
les six autres laissaient libre. La règle 8 ferme l'autre sortie : couper le
garde-fou qui tient la preuve. La règle 9 ferme la dernière : un faux objet qui
ment fait passer un test vert sur un comportement qui n'existe pas.

## 1. Nommer la panne

Le nom du test dit **quel comportement cassé** il attrape, pas quelle
fonction il appelle. `test_calculateTotal()` ne dit rien ; en le lisant seul,
personne ne sait ce qui a été cassé le jour où il devient rouge.

```javascript
// ❌ nomme la fonction, pas la panne
it('calculateTotal', () => { ... });

// ✅ nomme le comportement cassé qu'il attrape
it('applique la remise seulement au-delà de 100€', () => { ... });
```

## 2. Attendu dérivé indépendamment du code

La valeur attendue vient de la spécification, d'un calcul à la main, ou d'un
exemple réel — jamais recopiée de la sortie du code qu'on teste. Un attendu
qui sort d'un `print()` ou d'un `console.log()` collé dans l'assertion prouve
que le code fait ce qu'il fait, pas ce qu'il doit faire.

```python
# ❌ l'attendu vient d'avoir fait tourner le code une fois et copié le résultat
assert format_price(19.9) == "19,90 €"  # collé depuis la sortie observée

# ✅ l'attendu vient de la règle métier ("deux décimales, virgule, espace, €")
assert format_price(19.9) == "19,90 €"  # dérivé de la spec, pas de la sortie
```

L'exemple ci-dessus a la même ligne des deux côtés : c'est volontaire — rien
dans le code ne distingue un attendu recopié d'un attendu dérivé à la main.
Seule la façon dont il a été obtenu fait la différence, et c'est pour ça que
cette règle ne se vérifie pas au diff : elle se vérifie à l'écriture.

## 3. Pas de « change detector »

Un test qui casse à chaque refactor sans changement de comportement observable
— un ordre d'appels internes, une structure de données interne, un texte
entier figé — ne protège rien : il coûte à chaque refactor légitime, et il
laisse passer un vrai bug si celui-ci respecte la structure figée.

```javascript
// ❌ change detector : casse si l'implémentation change l'ordre des clés,
// même si le comportement observable ne change pas
expect(JSON.stringify(result)).toBe('{"id":1,"name":"a","active":true}');

// ✅ teste le comportement, insensible à l'ordre ou aux détails internes
expect(result).toMatchObject({ id: 1, name: 'a', active: true });
```

## 4. Pas d'assertion miroir

Une assertion qui recalcule le résultat avec la **même logique** que le code
testé passe forcément, quelle que soit la logique en cause — bonne ou
mauvaise. Le test double la logique, il ne la vérifie pas.

```python
# ❌ assertion miroir : le même calcul des deux côtés, toujours vrai
def test_apply_discount():
    price, rate = 100, 0.2
    assert apply_discount(price, rate) == price - price * rate  # même formule

# ✅ attendu littéral, dérivé à la main
def test_apply_discount():
    assert apply_discount(100, 0.2) == 80
```

Le lien avec la preuve du rouge (`preuve-du-rouge.md`) : une assertion miroir
peut très bien être rouge avant que le code n'existe — `apply_discount` non
défini fait échouer n'importe quelle assertion. Le rouge initial ne distingue
pas un test qui mord d'un test qui ne fait que refléter le code à venir ;
seules ces règles, lues à l'écriture, font cette différence.

## 5. Tester le contrat, pas l'implémentation

Un test donne des **entrées** et vérifie les **sorties observables** qu'elles
produisent : valeur rendue, fichier écrit, code de sortie, effet visible chez
l'appelant. Il ne regarde pas *comment* le code y arrive. Ce qui se passe entre
l'entrée et la sortie est libre de changer ; le contrat, non.

Deux interdits en découlent, parce qu'ils sont la forme la plus courante de
l'erreur :

- **Un mock qui vérifie les arguments exacts d'un `subprocess.run`** (ou de
  tout appel à un processus, un client réseau, un shell). Le test recopie la
  ligne de commande du code : renommer un drapeau équivalent, réordonner deux
  options, le casse sans rien avoir cassé ; et une commande fausse mais
  identique des deux côtés passe. Ce qui se teste, c'est l'effet — le fichier
  produit, le code de retour, la sortie — en faisant réellement tourner la
  commande sur une entrée jetable, ou en isolant la décision (quoi lancer) dans
  une fonction pure dont on teste le résultat.
- **Un test qui relit un fichier de CI** (workflow, Makefile, manifeste de
  tâches) pour y chercher une chaîne, au lieu de **faire tourner** ce qu'il
  décrit. Le texte du fichier peut contenir la bonne ligne et la CI échouer
  quand même ; il peut avoir été réécrit autrement et fonctionner très bien.
  Si le comportement compte, on l'exécute ; sinon, on ne le teste pas.

```python
# ❌ recopie l'implémentation : casse si l'ordre des options change,
# passe si la commande est fausse des deux côtés
run.assert_called_once_with(["convert", "-resize", "50%", src, dst], check=True)

# ✅ observe le contrat : une entrée, la sortie qu'elle produit
resize(src_100x100, dst)
assert image_size(dst) == (50, 50)
```

## 6. Ni prose, ni compte, ni recopie

Trois choses qu'un test n'affirme pas, parce qu'elles décrivent le code au lieu
de le vérifier :

- **De la prose.** Pas d'assertion sur une docstring, un README, un commentaire,
  le texte d'un prompt ou d'un message d'aide. Le jour où quelqu'un reformule,
  le test devient rouge sans qu'aucun comportement n'ait bougé — c'est un
  « change detector » (règle 3) appliqué à du texte. Si un prompt doit
  produire un comportement, c'est ce comportement qu'on observe.
- **Un compte.** Pas de « il y a 17 éléments » : le nombre change à chaque
  ajout légitime et ne prouve rien sur le contenu. Si l'invariant est « aucun
  élément ne manque », on affirme *lequel* doit être présent, ou la propriété
  que tous respectent.
- **Une recopie.** Pas de table, de liste ou de constante recopiée du code dans
  le test pour la comparer à l'original : c'est l'assertion miroir (règle 4) à
  l'échelle d'une structure. Deux copies qui doivent bouger ensemble ne
  vérifient que la discipline de celui qui les édite.

```python
# ❌ compte + recopie : casse à chaque ajout légitime, ne dit rien du contenu
assert len(HANDLERS) == 17
assert HANDLERS == {"a": handle_a, "b": handle_b, ...}  # copie du code

# ✅ un fait précis et observable
assert handle("a", payload) == expected_for_a
assert "b" in HANDLERS  # le cas dont on sait qu'il doit exister
```

## 7. Un test par panne nommée

Les règles 1 à 6 bornent la **qualité** d'un test, aucune n'en borne le
**nombre**. La **Preuve de fin** d'une étape de code, qui nomme le test et la panne
qu'il attrape, est donc son budget : une panne nommée, un test. Tout test en plus se justifie — *quelle autre panne
il attrape* que les tests déjà écrits laisseraient passer — dans un commentaire
du test (ou le message du commit rouge), que le relecteur lit, et dans le
rapport de l'exécutant. Sans cette justification, c'est du volume : il coûte à
écrire, à relire et à maintenir, et ne protège de rien de plus.

Origine : sur un dépôt applicatif suivi, un mois de plans exécutés a ajouté
+62 396 lignes de test pour +47 225 lignes de code, et 37 merges sur 53 ont
ajouté plus de test que de code (mesure du 2026-10-01).

## 8. Ne contourne pas un garde-fou pour passer

Un garde-fou rouge dit quelque chose : le contourner fait passer la preuve sans
que la chose qu'il garde soit faite. Cinq gestes le font, et le relecteur les
cherche dans le diff : un seuil abaissé (minimum de couverture ou de score
baissé, plafond de taille relevé) ; un test rendu plus facile (`.skip`, fichier
de test supprimé, assertion retirée) ; un vérificateur muselé (`@ts-ignore`,
`eslint-disable`) ; un stub ou un `catch` vide ; une exception ajoutée à une
liste d'exceptions. Durcir un garde-fou se fait sans bruit ; l'assouplir doit
faire du bruit : la justification se pose dans un commentaire du diff (ou le
message du commit), que le relecteur lit, et dans le rapport de l'exécutant.
Sans cette justification, le geste est signalé.

## 9. Un faux objet répond comme la vraie dépendance

Un mock, un stub ou un faux client remplace une dépendance réelle (base, API,
processus, fichier) pour isoler le code testé. Il ne rend, ne lève et n'écrit
rien que la **vraie dépendance** ne ferait. Sinon le test est vert sur un
comportement qui n'existe pas, et le code casse en vrai sans qu'aucun test ne
bouge. La règle 5 interdit de vérifier les arguments d'un faux ; celle-ci exige
qu'il réponde juste.

Deux formes courantes :

- **Une valeur que la vraie dépendance ne rend jamais** : un faux qui rend
  `"ok"` là où la vraie rend un entier, ou qui lève une exception que la vraie
  ne lève pas.
- **Une écriture avalée** : un faux qui n'enregistre rien alors que la vraie
  écrit, combiné à une lecture figée. Le test « vérifie » une persistance qui
  n'a jamais eu lieu.

```python
# ❌ le faux débit n'écrit rien et la lecture est figée : le test relit ce qu'il a posé lui-même
with mock.patch.object(banque, "debiter"), mock.patch.object(banque, "solde", return_value=90):
    payer("alice", 10)
    assert banque.solde("alice") == 90

# ✅ la vraie banque, sur une entrée jetable : le solde est réellement écrit
with mock.patch.dict(banque.SOLDES, {"alice": 100}, clear=True):
    payer("alice", 10)
    assert banque.solde("alice") == 90
```

Ce qu'une dépendance rend se lit dans sa doc, son type ou une réponse réelle
enregistrée, jamais dans la sortie du code testé (règle 2). Un faux calé sur une
réponse qu'on n'a jamais vue ne vaut guère mieux qu'une assertion miroir (règle 4).

---

*Adapté de [obra/superpowers](https://github.com/obra/superpowers) (MIT, Jesse Vincent /
Prime Radiant). Récupéré le 2026-09-23. Les règles 5 à 9 sont propres à ce plugin ; la règle 8 reprend les gestes de
[addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) (skill
`constraint-driven-development`, MIT). La règle 9 reprend l'idée du « mock drift »
de [mattpocock/skills](https://github.com/mattpocock/skills) (`skills/engineering/tdd/SKILL.md`,
MIT), récupéré le 2026-12-15, reformulée en français.
Modifications : quatre règles retenues sur les
deux principes de `writing-good-tests.md` (nommer la panne, attendu indépendant, pas de
change detector, pas d'assertion miroir — le principe « exercer le réel », sur les
mocks, n'a pas été repris de ce fichier : sa version « faux fidèle » est la règle 9), exemples reformulés en JS/Python génériques, lien ajouté
vers `preuve-du-rouge.md`.*
