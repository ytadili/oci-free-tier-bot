# oci-free-tier-bot

Relance automatiquement la création d'une instance **Oracle Cloud Always Free**
(VM.Standard.A1.Flex — 4 OCPU ARM / 24 Go RAM / 10 To de trafic, gratuit à vie)
jusqu'à ce qu'un créneau de capacité se libère, puis t'envoie un email.

Tourne sur **GitHub Actions**, toutes les 5 minutes, gratuitement et sans
carte bancaire — à condition que le repo soit **public** (minutes illimitées
uniquement dans ce cas ; un repo privé est limité à 2000 min/mois et sera
saturé en quelques jours).

## 0. Pourquoi aucune carte bancaire n'est nécessaire ici

- **GitHub Actions sur repo public** : gratuit et illimité, aucun moyen de
  paiement à fournir à GitHub pour ça.
- **Oracle Cloud** : la création du *compte* OCI demande une carte pour
  vérification d'identité (c'est Oracle, pas ce bot, qui l'exige). En
  revanche, Oracle ne facture **jamais** les ressources "Always Free" tant
  que tu ne bascules pas volontairement le compte de "Always Free/Trial"
  vers "Pay As You Go" dans la console. Tant que tu ne cliques pas sur ce
  bouton toi-même, il n'y a pas de facturation surprise possible.

## 1. Prérequis à récupérer dans la console Oracle Cloud

Cette partie est indépendante du problème de capacité — elle est gratuite et
disponible immédiatement, elle ne fait qu'attendre la VM elle-même.

1. Crée un compte sur [cloud.oracle.com](https://cloud.oracle.com) si ce
   n'est pas déjà fait (choisis une région proche, ex. `eu-marseille-1` ou
   `eu-paris-1`, tu ne pourras plus en changer facilement après).
2. **Tenancy OCID** : Profil (icône en haut à droite) → Tenancy → copie
   l'OCID.
3. **User OCID** : Profil → My profile → copie l'OCID.
4. **Clé API** : My profile → API keys → Add API key → "Generate API key
   pair" → télécharge la clé privée (`.pem`) → clique "Add" → une boîte de
   dialogue affiche un `config` avec le **fingerprint** et la **region** :
   note-les.
5. **Compartment ID** : Identity → Compartments. Tu peux utiliser le
   compartiment racine (= Tenancy OCID) ou en créer un dédié.
6. **Réseau (VCN + subnet)** : Networking → Virtual Cloud Networks →
   "Start VCN Wizard" → "Create VCN with Internet Connectivity" (les valeurs
   par défaut suffisent). Une fois créé, ouvre le VCN → Subnets → copie
   l'OCID du subnet public.
7. **Image OCID** : Compute → Images (ou Instances → Create instance → onglet
   Image, "Change image", filtre "Canonical Ubuntu", coche "aarch64" pour
   ARM) → copie l'OCID de l'image (ex. Ubuntu 24.04 aarch64).
8. **Availability domains** : visibles dans Compute → Instances → Create
   instance → "Availability domain" (ex. `fGoV:EU-MARSEILLE-1-AD-1`). Note
   tous ceux listés pour ta région (certaines régions n'en ont qu'un, d'autres
   trois — le script les essaie tous).
9. **Clé SSH** : si tu n'en as pas, génère-en une (`ssh-keygen -t ed25519`)
   et garde la **clé publique** (`.pub`) sous la main — c'est elle qui te
   permettra de te connecter à la VM une fois créée.

## 2. Notification par email (Gmail)

1. Active la validation en 2 étapes sur ton compte Google si ce n'est pas
   déjà fait.
2. Va sur [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
   → crée un mot de passe d'application → copie-le (16 caractères).
3. Ça ira dans le secret `EMAIL_APP_PASSWORD`.

## 3. Créer le repo GitHub (public)

```bash
cd oci-free-tier-bot
git init
git add .
git commit -m "init: oci free tier retry bot"
gh repo create oci-free-tier-bot --public --source=. --push
```

(Ou crée le repo à la main sur github.com en cochant "Public", puis
`git remote add origin ...` + `git push`.)

**Vérifie bien que le repo est public** (Settings → Danger Zone → Change
visibility) : c'est ce qui donne les minutes Actions illimitées.

## 4. Ajouter les secrets GitHub

Repo → Settings → Secrets and variables → Actions → New repository secret.
Crée un secret pour chacun :

| Secret | Valeur |
|---|---|
| `OCI_USER_OCID` | étape 1.3 |
| `OCI_FINGERPRINT` | étape 1.4 |
| `OCI_TENANCY_OCID` | étape 1.2 |
| `OCI_REGION` | ex. `eu-marseille-1` |
| `OCI_PRIVATE_KEY` | contenu du fichier `.pem` de l'étape 1.4, tel quel (colle le texte complet, retours à la ligne inclus — GitHub Secrets accepte le multi-ligne) |
| `OCI_COMPARTMENT_ID` | étape 1.5 |
| `OCI_SUBNET_ID` | étape 1.6 |
| `OCI_IMAGE_ID` | étape 1.7 |
| `OCI_SSH_PUBLIC_KEY` | contenu du fichier `.pub` de l'étape 1.9 |
| `OCI_AVAILABILITY_DOMAINS` | liste séparée par des virgules, ex. `fGoV:EU-MARSEILLE-1-AD-1` |
| `EMAIL_TO` | ton adresse email |
| `EMAIL_FROM` | ton adresse Gmail |
| `EMAIL_APP_PASSWORD` | étape 2, mot de passe d'application |

## 5. Tester

Repo → Actions → "Retry OCI Free Tier launch" → "Run workflow" (bouton
manuel via `workflow_dispatch`). Regarde les logs : tu dois voir des lignes
`No capacity in ...` (normal tant qu'il n'y a pas de créneau) ou une erreur
claire si un identifiant est mal configuré (dans ce cas tu reçois aussi un
email "Bot OCI : erreur inattendue").

Une fois le test manuel concluant, le cron `*/5 * * * *` prend le relais
automatiquement — rien d'autre à faire. Tu recevras l'email "VM Oracle Free
Tier créée !" dès qu'une instance sera provisionnée.

## 6. Une fois la VM créée

Va dans la console OCI (Compute → Instances) récupérer l'IP publique, puis :

```bash
ssh -i chemin/vers/ta_cle_privee_ssh ubuntu@IP_PUBLIQUE
```

C'est cette VM (10 To de trafic/mois gratuit, contrairement aux 1 Go de
Google Cloud) qui pourra ensuite héberger le vrai serveur WireGuard pour ton
VPN perso/partagé avec tes amis.
