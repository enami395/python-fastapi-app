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

## Partie 4 – CD, étape 1 : construire et publier l'image

### Q6. Pourquoi actions/checkout utilise-t-il ref: ${{ github.event.workflow_run.head_sha }} ? Que se passerait-il sans cela si un second push arrivait pendant que le CD tourne ?

Un workflow déclenché par `workflow_run` ne s'exécute pas sur le commit testé par la CI, mais sur **le dernier commit de `main`** au moment où il démarre. `head_sha` désigne précisément le commit que la CI vient de valider.

Sans cela, si un second push arrive pendant que la CI ou le CD tourne, le CD récupérerait ce nouveau commit, **pas encore testé**, et publierait une image non validée, avec un tag qui ne correspond pas au run de CI.

### Q7. Pourquoi publie-t-on l'image avec le tag SHA en plus de latest ?

`latest` est déplacé à chaque publication : il ne dit pas quelle version tourne. Le tag SHA est **unique et immuable** :

- **Traçabilité :** on sait exactement quel commit est déployé.
- **Retour arrière :** on peut redéployer une version précédente avec son tag.
- **Mise à jour fiable :** changer de tag dans le Deployment force Kubernetes à télécharger la nouvelle image et à lancer un rollout. Avec `latest`, la référence ne change pas et Kubernetes peut garder l'ancienne image.

### Q8. Comment la valeur sha_short passe-t-elle d'une étape à l'autre, puis d'un job à l'autre ?

1. **Step → step :** la step d'`id: meta` écrit `sha_short=...` dans le fichier `$GITHUB_OUTPUT`. Les steps suivantes du même job la lisent avec `${{ steps.meta.outputs.sha_short }}`.
2. **Job → job :** le job la déclare dans ses `outputs:` (`image_tag: ${{ steps.meta.outputs.sha_short }}`). Un autre job qui le cite dans `needs: docker-build-push` la lit avec `${{ needs.docker-build-push.outputs.image_tag }}`.

## Partie 5 – CD, étape 2 : l'infrastructure avec Terraform

### Q9. Différence entre terraform validate et terraform plan ? Lequel a besoin du cluster ?

- **`validate`** vérifie seulement la syntaxe et la cohérence des fichiers `.tf`, hors ligne. Il **n'a pas besoin du cluster**.
- **`plan`** compare la configuration au state et à l'état réel du cluster, puis liste ce qu'il faudrait créer, modifier ou supprimer. Il **a besoin d'accéder au cluster**, d'où le kubeconfig.

### Q10. Pourquoi -auto-approve est-il indispensable dans un robot ? Quel garde-fou le remplace ?

Sans `-auto-approve`, `apply` attend qu'on tape `yes`. Le robot n'a pas de clavier : il resterait bloqué ou échouerait.

**Garde-fou :** `plan -out=tfplan` enregistre le plan exact (lisible dans les logs), puis `apply tfplan` applique **uniquement ce plan**, sans rien recalculer. Et le CD ne démarre que si la CI (`fmt` + `validate`) est verte.

### 5.4 – Vérification

Le CD (run #2) est vert : Terraform a créé la ConfigMap `fastapi-config` dans `imanesaoudi2004-dev`.

![CD vert avec le job Terraform](cd-terraform-vert.png)

`oc get configmap fastapi-config -n imanesaoudi2004-dev -o yaml` → `APP_NAME: fastapi-starter`, `ENVIRONMENT: production`.

Remarque : un premier essai avait échoué (`configmaps is forbidden ... namespace "imanesaoudi2004-dev\r\n"`) car la variable `OPENSHIFT_NAMESPACE` contenait un retour à la ligne. Après correction de la variable, le job est passé.

### 5.5 – Terraform sans mémoire

Après **Re-run all jobs**, l'étape Apply échoue : `configmaps "fastapi-config" already exists`.

![Apply échoue : already exists](cd-terraform-already-exists.png)

### Q11. Pourquoi la 2e exécution a-t-elle échoué, et que contient le state ?

Au 1er run, Terraform a créé la ConfigMap et l'a noté dans `terraform.tfstate`, **sur le runner**. Le runner est détruit à la fin du job, et le state avec lui. Au 2e run, Terraform repart d'un state vide : il croit que la ConfigMap n'existe pas, tente de la créer, et le cluster répond qu'elle existe déjà.

Le **state** contient la liste des ressources gérées par Terraform, avec leurs identifiants réels (ici `imanesaoudi2004-dev/fastapi-config`), leurs attributs et les dépendances entre elles. C'est le lien entre le code et la réalité.

### Q12. Où le state est-il stocké maintenant ? Pourquoi ne jamais le committer ?

Grâce au **backend `kubernetes`**, le state est rangé dans un **Secret Kubernetes** de mon projet (`tfstate-default-fastapi-state`, dans `imanesaoudi2004-dev`). Il survit au runner, et chaque run le relit.

Il ne faut jamais le committer, et le `.gitignore` exclut `*.tfstate`, `*.tfstate.*`, `tfplan` et `.terraform/` :

- **Secrets en clair :** le state peut contenir des données sensibles (valeurs de ressources, identifiants).
- **Conflits :** une copie dans Git devient vite obsolète ou divergente si plusieurs personnes ou runs l'utilisent, et il n'y a pas de verrou. Le backend, lui, gère un **verrou** (lock).

## Partie 6 – CD, étape 3 : déployer l'application sur OpenShift

Les manifestes `k8s/` ne contiennent pas de namespace : il est fourni par le workflow (`-n $NAMESPACE`, depuis `vars.OPENSHIFT_NAMESPACE`). Image : `enamisa/fastapi-app`, remplacée par le tag SHA via `kubectl set image`.

### Q13. Différence entre readinessProbe et livenessProbe ?

- **readinessProbe :** « prêt à recevoir du trafic ? ». Si elle échoue, le pod est **retiré du Service** et ne reçoit plus de requêtes, mais il n'est pas redémarré.
- **livenessProbe :** « encore vivant ? ». Si elle échoue, Kubernetes **redémarre** le conteneur.

C'est la **readinessProbe** qui empêche un pod défectueux de recevoir du trafic pendant une mise à jour. Le rollout attend aussi qu'elle soit OK avant d'arrêter un ancien pod.

### Q14. À quoi sert maxUnavailable: 0 ?

Pendant la mise à jour, le nombre de pods **prêts** ne descend jamais sous `replicas` (2). Kubernetes crée d'abord un nouveau pod (`maxSurge: 1`), attend qu'il soit prêt, puis supprime un ancien.

Pour les utilisateurs, cela garantit **aucune coupure de service** : il y a toujours au moins 2 pods pour répondre.

### Q15. Pourquoi needs: [terraform-infra, docker-build-push] ?

Un job ne peut lire `needs.<job>.outputs` que pour les jobs **listés directement** dans son `needs`. La dépendance indirecte (via `terraform-infra`) suffit pour l'ordre, mais **pas** pour l'accès aux outputs. `k8s-deploy` a besoin de `needs.docker-build-push.outputs.image_tag` : il doit donc citer `docker-build-push` explicitement.

## Partie 7 – Rendre l'application publique avec une Route

### 7.1 – Route sans TLS

Host : `fastapi-route-imanesaoudi2004-dev.apps.rm2.thpm.p1.openshiftapps.com`. En `http://…/docs`, on obtient 200 (Swagger). En `https://…/docs`, on obtient 503 :

![HTTPS sans TLS : Application is not available](route-https-sans-tls.png)

### 7.2 – Route sécurisée (TLS edge)

`https://fastapi-route-imanesaoudi2004-dev.apps.rm2.thpm.p1.openshiftapps.com/docs` s'affiche avec le cadenas ; `http://` répond 302 → `https://`.

![HTTPS avec TLS edge](route-https-tls.png)

### 7.3 – Nouvelle route /medicine déployée automatiquement

Après le push de `GET /medicine`, la CI puis le CD (Build & Push → Terraform → Kubernetes) ont déployé la nouvelle version sans intervention manuelle :

![Swagger avec /medicine](medicine-docs.png)

![Réponse de /medicine en HTTPS](medicine-endpoint.png)

### Q16. Différence entre un Service et une Route ? Pourquoi les deux ?

- **Service (ClusterIP) :** adresse **interne** stable, qui répartit le trafic vers les pods `app: fastapi`.
- **Route :** expose ce Service **sur Internet** avec un nom d'hôte public, via le routeur OpenShift.

Il faut les deux : la Route pointe vers le Service, et le Service pointe vers les pods.

### Q17. Pourquoi http://…/docs marchait mais pas https://…/docs ?

La Route n'avait **aucune config TLS** : le routeur ne savait servir que du HTTP pour elle. En HTTPS, il ne trouve aucune route correspondante, d'où « Application is not available ». Le problème venait de la Route, pas des pods. On l'a corrigé avec `tls: termination: edge`.

## Partie 8 – La preuve : un git push met l'application à jour

### 8.1 – Relevé avant / après (expérience A)

| Élément | Commande | Avant | Après |
|---|---|---|---|
| Message de l'API | `curl https://<HOST>/` | `{"message":"the server is now active"}` | _à compléter_ |
| Tag de l'image | `oc get deployment … -o jsonpath=…image` | `enamisa/fastapi-app:1647adb` | _à compléter_ |
| Noms des pods | `oc get pods -n imanesaoudi2004-dev` | `fastapi-deployment-7d95cb6fcb-46gkn`, `fastapi-deployment-7d95cb6fcb-btbj2` | _à compléter_ |
| Historique des révisions | `oc rollout history deployment/fastapi-deployment` | dernière révision : **12** | _à compléter_ |

### 8.2 – Expérience A : CI rouge, CD ignoré

**Remarque :** au premier push (`2508267`), la CI était verte à tort. La condition `if ls tests test_*.py *_test.py` renvoyait le code 2 (aucun `test_*.py` à la racine), donc pytest était sauté. J'ai corrigé avec `if [ -d tests ]` (commit `faac6a8`).

Après la correction, la CI est **rouge** (`test_root_message` attend l'ancien message) et le CD #12 apparaît avec tous ses jobs **skipped**. Le déploiement n'a pas bougé : image `2508267`, mêmes pods, révision 14.

![CI rouge et CD ignoré](ci-rouge-cd-skipped.png)

### Q18. Pourquoi le CD apparaît-il alors qu'il n'a rien déployé ? Quelle ligne ?

`on: workflow_run: types: [completed]` déclenche le CD à **chaque fin** de CI, qu'elle réussisse ou échoue. C'est la ligne `if: ${{ github.event.workflow_run.conclusion == 'success' }}` du job `docker-build-push` qui le fait sauter (skipped). Les jobs suivants sont sautés eux aussi, via `needs`.

### Q19. Pourquoi le nouveau titre n'est-il visible qu'après le déploiement des nouveaux pods ?

Un conteneur lit ses variables d'environnement (`envFrom: configMapRef`) **une seule fois, au démarrage**. Modifier la ConfigMap ne change pas les pods déjà lancés : seuls les nouveaux pods créés par le rollout lisent le nouveau `APP_NAME`.
