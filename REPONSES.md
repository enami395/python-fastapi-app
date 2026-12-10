# TP – CD d'une API FastAPI sur OpenShift

Namespace : `imanesaoudi2004-dev`

- **App (HTTPS) :** https://fastapi-route-imanesaoudi2004-dev.apps.rm2.thpm.p1.openshiftapps.com
- **Run CD vert (Build & Push → Terraform → Kubernetes) :** https://github.com/enami395/python-fastapi-app/actions/runs/48452319586
- **State persistant :** `oc get secrets | grep tfstate` → `tfstate-default-fastapi-state   Opaque   1`

**Q1.** Le cluster kind est éphémère : il est détruit à la fin du job et n'a pas d'URL publique. On ne peut donc pas voir une app en ligne se mettre à jour.

**Q2.** Le kubeconfig donne accès au cluster. Dans un secret, il est chiffré et masqué dans les logs, et l'Environment le réserve aux jobs `production`. Un secret est sensible et illisible après création ; une variable n'est pas sensible et reste lisible.

**Q3.** Pour le cache Docker : les dépendances changent rarement. Si on les installe avant de copier le code, un changement de code ne relance pas `pip install`.

**Q4.** Moindre privilège : un attaquant n'a pas les droits root. OpenShift interdit root par défaut (SCC), car le cluster est partagé.

**Q5.** Le job `k8s-validate` (kubeconform). L'erreur est détectée en quelques secondes, avant le CD, et n'atteint jamais le cluster.

**Q6.** `workflow_run` s'exécute sur le dernier commit de `main`. `head_sha` garantit qu'on publie le commit testé par la CI, pas un commit plus récent et non testé.

**Q7.** `latest` bouge à chaque publication. Le tag SHA est unique : il donne la traçabilité, permet le retour arrière et force le rollout.

**Q8.** D'une step à l'autre : `$GITHUB_OUTPUT`, lu avec `steps.meta.outputs.sha_short`. D'un job à l'autre : `outputs:` du job, lu avec `needs.docker-build-push.outputs.image_tag`.

**Q9.** `validate` vérifie la syntaxe hors ligne, sans cluster. `plan` compare avec le state et le cluster réel : il a besoin du cluster.

**Q10.** Sans `-auto-approve`, Terraform attend « yes » au clavier, et le robot reste bloqué. Garde-fou : `plan -out=tfplan` fige le plan, et `apply tfplan` applique exactement ce plan.

![Terraform crée la ConfigMap](cd-terraform-vert.png)
![Re-run : already exists](cd-terraform-already-exists.png)

**Q11.** Le state local était sur le runner, détruit après le 1er run. Au 2e run, Terraform repart de zéro et recrée une ConfigMap qui existe déjà. Le state contient les ressources gérées, leurs IDs réels et leurs attributs.

**Q12.** Dans un Secret Kubernetes (`tfstate-default-fastapi-state`), via le backend `kubernetes`. Il ne faut pas le committer : il peut contenir des données sensibles, et Git n'offre pas de verrou. Le `.gitignore` exclut `*.tfstate*`, `tfplan` et `.terraform/`.

**Q13.** La readiness indique si le pod est prêt : sinon, il est retiré du Service. La liveness indique s'il est vivant : sinon, il est redémarré. C'est la **readiness** qui protège le trafic pendant une mise à jour.

**Q14.** Aucun pod n'est retiré avant qu'un nouveau soit prêt. Il n'y a donc aucune coupure de service pendant le déploiement.

**Q15.** On ne peut lire `needs.X.outputs` que si X est listé directement dans `needs`. Il faut `docker-build-push` pour `image_tag`.

![HTTPS sans TLS](route-https-sans-tls.png)
![HTTPS avec TLS edge](route-https-tls.png)
![/medicine déployée automatiquement](medicine-docs.png)
![Réponse de /medicine](medicine-endpoint.png)

**Q16.** Le Service est une adresse interne stable vers les pods. La Route expose ce Service sur Internet. La Route pointe vers le Service, qui pointe vers les pods.

**Q17.** La Route n'avait pas de config TLS, donc le routeur ne servait que du HTTP. Le problème venait de la Route, pas des pods.

## Partie 8 – Relevé avant / après

| Élément | Avant | Après |
|---|---|---|
| Message | `the server is now active` | `Bonjour de Imane - version 2` |
| Image | `enamisa/fastapi-app:1647adb` | `enamisa/fastapi-app:3da8947` |
| Pods | `…-7d95cb6fcb-46gkn`, `…-7d95cb6fcb-btbj2` | `…-5559558fdc-cjrhk`, `…-5559558fdc-sbzkw` |
| Révision | 12 | 16 |

![CI rouge, CD ignoré](ci-rouge-cd-skipped.png)

## Expérience B – Infra modifiée par Git

![Terraform : 1 changed](terraform-1-changed.png)

- ConfigMap : `{"APP_NAME":"api-imane","ENVIRONMENT":"production"}`
- `curl -s https://<HOST>/openapi.json | head -c 200` → `{"openapi":"3.1.0","info":{"title":"api-imane","version":"0.1.0"}, ...`

**Q18.** `on: workflow_run: types: [completed]` déclenche le CD même si la CI échoue. La ligne `if: ${{ github.event.workflow_run.conclusion == 'success' }}` fait sauter les jobs.

**Q19.** Un conteneur lit ses variables d'environnement au démarrage seulement. Seuls les nouveaux pods voient le nouveau `APP_NAME`.

## Partie 9 – Échec contrôlé et retour arrière

Faute `app.mainn:app` dans le Dockerfile : CI verte, mais Rollout Status en timeout. Le pod est en `CrashLoopBackOff` (`No module named 'app.mainn'`), et le site répond toujours (anciens pods conservés).

![Rollout Status en timeout](rollout-timeout.png)
![Retour arrière manuel](rollout-undo.png)

**9.4 :** l'étape `if: failure()` lance `kubectl rollout undo`. Le job reste rouge, mais le cluster revient seul à la version saine.

![Retour arrière automatique](rollback-auto.png)

**Q20.** Après 120 s sans pods prêts, `rollout status` échoue et le job devient rouge, mais rien n'est supprimé. Avec `maxUnavailable: 0` et la readinessProbe, le nouveau pod n'est jamais prêt, donc il ne reçoit pas de trafic, et les anciens pods continuent de servir les utilisateurs.

**Q21.** `rollout undo` ne corrige que le cluster : Git contient toujours la faute, et le prochain push la redéploierait. Il faut corriger la source de vérité avec `git revert` (ou un fix), puis `git push`.
