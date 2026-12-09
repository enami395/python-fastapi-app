# TP – Déploiement continu (CD) d'une API FastAPI sur OpenShift

Projet OpenShift (`<NAMESPACE>`) : `imanesaoudi2004-dev`

## Partie 0 – Pourquoi OpenShift ?

### Q1. Un cluster kind lancé dans le job GitHub Actions fonctionne gratuitement. Pourquoi ne permet-il pas de « constater » un déploiement continu comme nous voulons le faire dans ce TP ?

Un cluster kind lancé dans un job GitHub Actions est **éphémère** : il est créé au début du job, sur la machine du runner, et détruit avec elle à la fin du job.

- **Aucune durée de vie :** l'application déployée disparaît dès que le job se termine. On ne peut pas la voir tourner, ni constater qu'un nouveau `git push` met à jour une application **déjà en ligne** : chaque run repart d'un cluster vide.
- **Aucune adresse publique :** le cluster n'existe que dans la machine du runner. Il n'a pas d'URL accessible depuis Internet, donc impossible d'ouvrir l'application dans un navigateur.

kind permet de vérifier que les manifestes et Terraform **fonctionnent**, mais pas de **voir** un déploiement continu dans la durée. Il faut pour cela un cluster persistant et joignable depuis Internet, comme le Sandbox OpenShift.

## Partie 1 – Préparation

### Q2. Pourquoi le kubeconfig est-il stocké dans un secret d'un Environment GitHub plutôt que dans le dépôt, et quelle est la différence entre un secret et une variable GitHub ?

Le kubeconfig contient un token qui donne accès au cluster, comme un mot de passe. Dans le dépôt, il serait lisible par toute personne qui voit le code, et resterait pour toujours dans l'historique Git, même après suppression. Dans un secret GitHub, il est stocké chiffré, n'est jamais affiché, et est masqué (`***`) dans les logs.

Le placer dans l'Environment `production` le limite en plus aux seuls jobs qui déclarent `environment: production`. On peut aussi y ajouter des règles de protection, comme une validation manuelle ou une restriction à la branche `main`.

- **Secret :** valeur sensible (token, mot de passe), chiffrée, illisible après création, masquée dans les logs. On l'utilise avec `${{ secrets.NOM }}`.
- **Variable :** valeur non sensible (nom de namespace, URL), lisible en clair dans les paramètres et dans les logs. On l'utilise avec `${{ vars.NOM }}`.

## Partie 2 – Docker : empaqueter l'application

### Q3. Pourquoi le Dockerfile copie-t-il requirements.txt et installe-t-il les dépendances avant de copier le code de l'application ?

Docker construit l'image couche par couche et réutilise du cache toute couche dont les fichiers n'ont pas changé. Les dépendances (`requirements.txt`) changent rarement, le code change à chaque commit. En les installant d'abord, une modification du code n'invalide que la couche `COPY ./app` : l'installation des dépendances, longue, est reprise du cache. Le build passe de plusieurs dizaines de secondes à quelques secondes.

### Q4. Pourquoi est-il important que le conteneur tourne avec USER appuser plutôt qu'en root, et pourquoi OpenShift y est-il particulièrement attentif ?

C'est le principe du moindre privilège : si l'application est compromise, un attaquant n'obtient que les droits limités de `appuser`, et non ceux de root. Il ne peut ni modifier le système du conteneur, ni installer d'outils, et il a beaucoup moins de chances de s'échapper vers la machine hôte.

OpenShift interdit par défaut les conteneurs root : ses règles de sécurité (Security Context Constraints) lancent chaque conteneur avec un utilisateur non privilégié, imposé par le cluster. Le cluster est partagé entre de nombreux utilisateurs, comme dans le Sandbox : un conteneur root mettrait en danger les autres projets.

## Partie 3 – Mettre à jour la CI

### Q5. Un collègue écrit un fichier k8s/deployment.yml avec une faute dans la structure YAML. Quel job de la CI l'arrête, et en quoi est-ce préférable de le découvrir à cet endroit plutôt qu'au moment du déploiement ?

C'est le job **`k8s-validate`** (kubeconform) qui l'arrête : il vérifie que chaque manifeste de `k8s/` respecte le format attendu par Kubernetes.

Le découvrir dans la CI est préférable :

- l'erreur est signalée en quelques secondes, avant la fusion dans `main` ;
- le CD ne démarre que si la CI est verte : l'erreur n'atteint jamais le cluster ;
- au déploiement, la même erreur ferait échouer la mise en production, ou laisserait l'application à moitié mise à jour.
