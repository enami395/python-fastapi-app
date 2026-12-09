# TP – Déploiement continu (CD) d'une API FastAPI sur OpenShift

Projet OpenShift (`<NAMESPACE>`) : `imanesaoudi2004-dev`

## Partie 0 – Pourquoi OpenShift ?

### Q1. Un cluster kind lancé dans le job GitHub Actions fonctionne gratuitement. Pourquoi ne permet-il pas de « constater » un déploiement continu comme nous voulons le faire dans ce TP ?

Un cluster kind lancé dans un job GitHub Actions est **éphémère** : il est créé au début du job, sur la machine du runner, et détruit avec elle à la fin du job.

- **Aucune durée de vie :** l'application déployée disparaît dès que le job se termine. On ne peut pas la voir tourner, ni constater qu'un nouveau `git push` met à jour une application **déjà en ligne** : chaque run repart d'un cluster vide.
- **Aucune adresse publique :** le cluster n'existe que dans la machine du runner. Il n'a pas d'URL accessible depuis Internet, donc impossible d'ouvrir l'application dans un navigateur.

kind permet de vérifier que les manifestes et Terraform **fonctionnent**, mais pas de **voir** un déploiement continu dans la durée. Il faut pour cela un cluster persistant et joignable depuis Internet, comme le Sandbox OpenShift.
