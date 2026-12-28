# Le renard de 5 cm : essais de remplissage

*L'atelier de Soizig · Brother Innov-is NV870 SE · cadre moyen 10 × 10 cm*

## Pourquoi ces essais ?

Le premier renard de 5 cm est réussi, mais le **remplissage tire trop sur le tissu** : le
tissu fronce autour du masque et la bordure ne tombe plus exactement sur le bord du
remplissage.

Cela s'explique facilement. Chaque point de broderie est un fil tendu. Quand on en met
des centaines les uns à côté des autres :

- **le tissu se resserre dans le sens du point** : la forme brodée devient plus courte
  dans ce sens. C'est le *tirage* ;
- **il s'élargit un peu dans l'autre sens**, parce que les fils se poussent entre eux.

Trois réglages agissent sur ce phénomène :

| Réglage dans l'atelier | Ce qu'il change | Effet sur le tirage |
|---|---|---|
| **Remplissage** (Léger / Normal / Dense) | L'écart entre deux rangs de points | Plus c'est serré, plus il y a de fil, plus ça tire |
| **Sens du remplissage** (Réglages avancés) | La direction des points | Le tissu se resserre dans ce sens : mieux vaut piquer dans le sens court de la forme |
| **Compensation de tirage** (Réglages avancés) | La forme est brodée un peu plus grande | Elle rattrape ce que le tirage va reprendre |

**Règle pratique :** sur un coton avec stabilisateur, on compte en général entre 0,2 et
0,4 mm de compensation. Pour une petite forme, on évite le remplissage « Dense » : il y a
peu de place, et le fil s'accumule vite.

## Les quatre broderies

Elles ont toutes la même taille, 5 cm, et sont faites en fil noir dans le cadre moyen.
On change **une seule idée à la fois** pour bien voir son effet. Ces réglages ne
s'appliquent qu'aux formes remplies : le masque, les oreilles et le museau. Le cercle et
les petits traits restent les mêmes.

### 0 — La référence (déjà brodée)

Fichier : `RENARD_5cm_0_reference.pes`, celui de l'export.

C'est le point de départ, avec un remplissage **dense** et une bordure fine.

Réglages, retrouvés à partir du fichier (même nombre de points et de sauts) :

- Largeur : 5 cm, cadre moyen 10 × 10
- Style des formes : **Remplies**
- Style des traits : **Point triple**
- Remplissage : **Dense**
- Bordure au point satin : **oui, 1 mm**
- Épaisseur maximale d'un trait : 1,5 mm
- Sens du remplissage : 45° ; longueur des points : 3 mm
- Sous-couche de renfort : oui
- Compensation de tirage : 0,15 mm (réglage du tissu « Coton », supposé)

**Résultat observé :** joli dessin, mais le tissu fronce et la bordure se décale du
remplissage.

### A — Moins serré

Fichier : `RENARD_5cm_A_moins_serre.pes` (environ 2 940 points, 6 min)

On se demande si **moins de fil** suffit à arrêter le froncé.

Ce qui change par rapport à la référence :

- Remplissage : **Normal** au lieu de Dense
- Compensation de tirage : **0,25 mm** au lieu de 0,15

**À regarder :** le tissu fronce-t-il moins ? Le remplissage couvre-t-il encore bien, ou
voit-on le tissu entre les rangs ?

### B — Changer le sens du point

Fichier : `RENARD_5cm_B_sens_du_point.pes` (environ 2 920 points, 6 min)

On reprend l'essai A, mais les points du remplissage sont **verticaux** au lieu d'être en
biais.

Le masque est une bande longue et basse. En piquant de haut en bas, le tissu se resserre
dans la **hauteur** du masque, qui est courte, et non dans sa longueur : la déformation
devrait se voir beaucoup moins.

Ce qui change par rapport à A :

- Sens du remplissage : **90°** au lieu de 45°

**À regarder :** le masque garde-t-il sa forme rectangulaire ? Les bouts du masque
restent-ils bien sous la bordure ?

### C — Remplissage léger et bordure qui couvre

Fichier : `RENARD_5cm_C_bordure_couvrante.pes` (environ 2 530 points, 5 min)

On met **peu de fil** dans le remplissage, avec une **bordure plus large** et une
compensation plus forte. La bordure satin cache le bord du remplissage : si le
remplissage rétrécit un peu, ça ne se voit plus.

Ce qui change par rapport à B :

- Remplissage : **Léger**
- Bordure au point satin : **1,5 mm** au lieu de 1 mm
- Compensation de tirage : **0,30 mm**

**À regarder :** le contour est-il net ? Le remplissage léger paraît-il assez plein, ou
voit-on le tissu ?

## Comment comparer

1. Brodez les quatre renards sur **le même tissu**, avec **le même stabilisateur**, dans
   le même cadre bien tendu.
2. Pour chacun, notez :
   - le tissu : il reste plat, il fronce un peu ou il fronce beaucoup ;
   - le bord : la bordure tombe-t-elle pile sur le remplissage, ou voit-on un espace ?
   - la couverture : le remplissage est-il bien plein, ou voit-on le tissu ?
   - le toucher : souple ou raide ?
3. Le meilleur renard donne les réglages à garder pour ce tissu. On peut ensuite les
   enregistrer dans la carte « 5. Essais sur tissu » de l'atelier.

**Rappel :** pendant la broderie, la machine s'arrête quelques secondes entre deux pièces
séparées pour **couper le fil**. C'est normal, ce sont les coupes automatiques.

## Refaire ces fichiers dans l'atelier

Ouvrez `zorro.svg`, réglez la largeur sur 5 cm et le cadre sur « Moyen », puis reportez
les réglages ci-dessus. Le blanc du fond doit rester **décoché** dans « 4. Les fils de
l'image ».
