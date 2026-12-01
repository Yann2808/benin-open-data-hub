# Bénin Open Data Hub — contexte pour Claude Code

Projet data personnel de Yann : indicateurs publics du Bénin comparés à 6 voisins
(TGO, NGA, BFA, NER, CIV, SEN) + catalogue des données disponibles sur le pays.
Objectif : projet vitrine « data product », contribution à l'écosystème data/IA béninois
(SNIAM 2023-2027, programme 2026-2033). Répondre en français.

## Architecture
- `ingestion/` (Python) → DuckDB `warehouse/benin.duckdb`, schéma `raw.*` (tout en varchar)
  - `worldbank.py` : API World Bank v2, 31 indicateurs × 7 pays × 2000-2025 (25 WDI + 6 WGI, même adresse). **Source indispensable.**
    Définitions officielles via `/v2/fr/indicator` (repli sur l'anglais si la traduction est vide) → `raw.wb_indicator_meta`.
  - `nada.py` : catalogue INStaD (nada.instad.bj). **Source optionnelle** : un échec ne bloque pas le pipeline.
  - `odfa.py` : portail Open Data for Africa — Bénin (Knoema, BAD) via son API. `make run` rafraîchit le catalogue,
    `make odfa` collecte tous les jeux (reprise : `data/raw/odfa/<id>.parquet`, `--refresh` pour tout recollecter).
    robots.txt interdit `/api/1.0/sdmx` : ne jamais l'appeler. Licence de chaque jeu dans `mart_odfa_datasets`.
    Le téléchargement des valeurs renvoie 403 (Cloudflare « Just a moment ») : **ne pas contourner** la protection ;
    voie légitime = identifiants API (`ODFA_APP_ID` / `ODFA_APP_SECRET`, lus par le code) ou contact du portail.
  - `manual.py` : fichiers data.gouv.bj déposés à la main dans `data/manual/` et déclarés dans `config/sources.yml`
    (data.gouv.bj interdit la collecte automatisée dans son robots.txt : ne jamais scraper).
  - `health.py` : baromètre de l'accès aux sources (section `source_health` de la config) : un GET sans retry par
    source à chaque collecte → `raw.source_health`, cumulé, jamais écrasé ; rechargé depuis `exports/source_health.parquet`
    sur un entrepôt neuf (CI). Collecte interdite : seul `/robots.txt` est testé.
  - `odin.py` (scores ODIN, CC BY 4.0, API JSON du site non documentée), `gbif.py` (agrégats annuels, api.gbif.org),
    `hdx.py` (catalogue CKAN, groupe `ben`) : **sources optionnelles**, jamais en démo. Voir `docs/audit_sources.md`.
  - `arcep.py` : **prototype expérimental**, non branché sur `make run` : lit un PDF ARCEP déposé à la main →
    `data/raw/arcep/` (non versionné). Mentions légales ARCEP : reproduction interdite sans accord écrit → rien n'est publié.
  - `catalog_sources` (config) : sources auditées seulement référencées (budget DGB, ARCEP, IGN) → `raw.catalog_sources`.
  - `common.py` : HttpClient (`get_json` / `post_json`, retries sur 5xx/429/timeouts, pas sur 4xx), snapshots JSONL dans `data/raw/`,
    `drop_demo_rows` : une collecte réelle (`run.py` sans `--offline`) purge d'abord les lignes de démo.
- `transform/` (dbt-duckdb) : staging (vues) → marts (tables) : dim_country, dim_indicator,
  fct_indicator_values (avec `collection_status` collectée/démo), mart_latest_values, mart_benin_scorecard,
  mart_data_catalog (types : indicateur, enquête, fichier déposé, jeu de données, source référencée), mart_odfa_datasets,
  mart_source_availability, mart_odin_scores, mart_gbif_yearly. 53 tests dbt, 62 tests pytest (dont deux tests
  de l'app avec `AppTest`).
- `app/streamlit_app.py` : 8 pages `st.navigation` (menu en haut, replié dans un menu latéral sur téléphone ; adresses `/fiche-pays`, `/investir`, etc.) : Tableau de bord, Fiche pays, Investir au Bénin, Comparer, Open Data for Africa,
  Catalogue, Accès aux données, Méthode. Une fonction `page_*` par page, routeur en fin de fichier ; le test de fumée les ouvre toutes. Définition, unité, année et source à côté de chaque chiffre (`definition_md`,
  `source_line`). Abonnements (« pour 100 habitants ») et personnes (« % de la population ») jamais confondus :
  `tests/test_labels.py` le vérifie. Investir : marché (zones Bénin / + frontaliers / + reste du hub), structure de l'économie,
  stabilité sur 10 ans (moyenne et écart-type croissance/inflation, monnaie base 100 en 2015), crédit, IDE, ouverture.
  gouvernance (6 scores WGI de 0 à 100, section 4, masquée tant que les exports ne les contiennent pas).
  Pas de Doing Business (arrêté en 2021). WGI : l'API ne publie pas de définition → champ `definition` dans
  `config/sources.yml` (« rédigée par le hub »), champ `source: wgi` pour le nom et le lien de la source
  (`dim_indicator.source_db`). Un score sur 100 évolue en points, comme un % (`change_in_points`, SQL et pandas).
  Fiche pays : `country_profile()` refait en pandas le calcul de `mart_benin_scorecard` pour n'importe quel pays
  (à garder aligné avec le SQL) ; sélecteur lié à l'URL (`?pays=Togo`, libellé du pays).
  `app/odfa_catalog.py` : titres ODFA lisibles depuis les slugs, thème estimé par mots-clés, famille de producteur,
  âge des jeux (`update_period`, `age_table`).
  Lit DuckDB en local, ou `exports/*.parquet` une fois hébergé. Streamlit ≥ 1.50 (metrics avec sparklines, badges).
  `query()` passe par un cache (`_cached_query`, ttl 1 h) dont la clé inclut `data_version()` (nom, date et taille
  de l'entrepôt ou des `exports/*.parquet`) : un refresh est visible dès le chargement suivant, sans « Reboot app ».
  Thème dans `.streamlit/config.toml` (vert Bénin `#0F7B4B`, Inter / Space Grotesk, clair imposé).
  Couleurs des pays attribuées par code ISO, jamais par rang : le Bénin en vert, chaque voisin sa couleur.
  Graphiques : **Altair** via `app/charts.py` (`hbars`, `vbars`, `stacked_hbars`, `lines`, `position_strip`,
  `labeled_scatter`) et `show_chart(chart, description)`. Pas de Plotly : 4,6 Mo de JS, premier graphique
  20 s plus tard sur un Android d'entrée de gamme simulé (mesure du 2026-10-25). Un seul graphique Plotly
  suffirait à recharger tout le moteur. Au toucher, la valeur s'écrit en haut du graphique (Vega n'affiche
  ses infobulles qu'à la souris). Accessibilité : forme par pays (`SHAPES`), textes ≥ 12 px, contraste
  ≥ 4,5 (`charts.contrast`, testé), description `alt` sur chaque graphique.
  Mobile : légendes en HTML avec `chart_key` / `country_key`, chiffres clés dans `kpi_row` (2 par ligne
  sous 640 px), `st.pills` plutôt que `multiselect` pour les petites listes.
  Parcours : `PAGE_ORDER` / `PAGE_BY_TITLE` (routeur) servent aux raccourcis de l'accueil et au lien « Page suivante » ;
  `theme_filter` (pastilles par thème) au-dessus des cartes `indicator_cards`. Vérifier en 390 px de large avant de merger.
- `.github/workflows/refresh.yml` : tests à chaque push et PR ; collecte réelle chaque lundi 05:17 UTC
  (ou `workflow_dispatch`), dbt build, export Parquet commité sur `main` par `github-actions[bot]`.
  Garde-fou avant l'export : le job échoue (rien n'est publié) si `dim_country`, `fct_indicator_values` ou
  `mart_latest_values` est vide ou perd plus de 20 % de ses lignes par rapport à l'export en place.
  Les tests dbt passent sur des tables vides : ils ne protègent pas de ce cas.
- `.github/workflows/monitor.yml` : toutes les 6 h, `scripts/monitor_app.py` ouvre l'app en ligne avec Playwright
  (dépendance de la CI seulement) : erreur Python, « données indisponibles », accueil absent ou app en veille
  (réveillée au passage), plus dernière collecte réussie de plus de 8 jours → issue « [monitoring] App en ligne KO »,
  fermée seule au retour à la normale. `refresh.yml` ouvre de même « [monitoring] Collecte hebdomadaire en échec ».
  Le serveur répond « ok » même quand l'app plante : seul un vrai navigateur voit la panne.
- `.devcontainer/` : config Codespaces générée par Streamlit Cloud (lance l'app sur le port 8501).
- Skill Claude Code `developing-with-streamlit` : lien symbolique local (ignoré par Git), recréé par `streamlit skills`.
- Ajouter un indicateur ou un pays : uniquement `config/sources.yml`. Champ `section` : « tableau de bord » (défaut)
  ou « investir » → colonne `dim_indicator.section`. Le tableau de bord et la fiche pays ne montrent que la première.

## Commandes
`make venv` · `make install` · `make demo` (données synthétiques) · `make run` · `make transform` ·
`make app` · `make test` · `make docs` · `make diagnose`. Le Makefile utilise `.venv/` même non activé.
`make docs` sert la doc dbt sur le port 8081 (`DOCS_PORT`) : 8080 est pris par Jenkins sur le Mac de Yann.
La doc dbt n'est pas encore en ligne (voir Prochaines étapes).

## Environnement de Yann (important)
- MacBook Pro **Intel x86_64**, macOS ancien (≤ 11). Conda installé avec `(base)` actif par défaut.
- **Toujours travailler dans `.venv`** (Python 3.12, créé depuis le Python de conda), jamais dans conda base :
  dbt lancé depuis conda base a été tué (`Killed: 9`).
- `pyarrow` doit rester **< 18** sur ce Mac (plus de wheels macOS < 12 ensuite → compilation Rust qui échoue).
  Déjà géré par un marqueur dans `requirements.txt` ; installer avec `pip install --prefer-binary`.
- Le Python système (`python3` de macOS) est trop ancien : ne pas l'utiliser.

## État au 2026-12-01
- ✅ Dashboard public : https://bj-odh.streamlit.app/ (Streamlit Community Cloud, branche `main`,
  fichier `app/streamlit_app.py`, visibilité publique). Redéploiement automatique à chaque commit sur `main`.
- ✅ Dépôt public https://github.com/Yann2808/benin-open-data-hub. PR mergées : #1 (ODFA, dashboard),
  #5 (Investir ; la #4 visait la mauvaise branche), #7 (mission de nuit du 2026-10-21 : baromètre d'accès,
  définitions, âge ODFA, audit, ODIN, GBIF, HDX, exports CSV), #8 à #10 (navigation par pages, parcours,
  graphiques Altair : mobile et accessibilité), #11 (`make docs` sur le port 8081), #12 (cache invalidé à chaque refresh),
  #13 (gouvernance WGI sur la page Investir, 2026-11-14), #14 (exports vides, voir l'incident ci-dessous).
- ✅ Collecte hebdomadaire OK (dernière : 2026-11-30) : 31 indicateurs (25 WDI + 6 WGI), 5 414 valeurs.
- ⚠️ Incident du 2026-11-23 au 2026-11-30 : API World Bank en panne (timeouts puis 502) pendant la collecte ;
  les marts vides ont été publiés et l'app en ligne plantait (`IndexError` sur le pays focus). Découvert
  une semaine plus tard, en ouvrant l'app à la main. Corrigé par la PR #14 : exports du 16/11 restaurés,
  garde-fou dans `refresh.yml`, message « données momentanément indisponibles » dans l'app.
- ✅ Catalogue ODFA : 1 107 jeux inventoriés ; ❌ valeurs non collectées (403 Cloudflare, voir plus haut).
- ❌ INStaD (nada.instad.bj) : 404 à chaque test du baromètre depuis le 2026-10-12 (dernier : 2026-11-02).
- ❌ data.gouv.bj : le domaine ne résout plus en DNS depuis le 2026-10-20 (dernier test : 2026-11-04).
- ⏳ `RAPPORT_NUIT.md` (non versionné) : décisions encore en attente (ARCEP, budget DGB, IGN, R&D, ODIN, HDX).

## Prochaines étapes
0. Décisions de `RAPPORT_NUIT.md`, section 4 : demandes de licence ARCEP, budget DGB et IGN (débloquent la carte
   par commune), affichage de la R&D.
1. Accès API ODFA (identifiants `ODFA_APP_ID` / `ODFA_APP_SECRET`) pour collecter les valeurs.
2. Revérifier l'API INStaD quand le site sera revenu (`make diagnose`).
3. v0.2 : premiers jeux data.gouv.bj (éducation, santé), carte par commune.
4. Doc dbt en ligne sur GitHub Pages (https://yann2808.github.io/benin-open-data-hub/) : dans `refresh.yml`,
   après `dbt build`, `dbt docs generate --static` (→ `target/static_index.html`), puis `upload-pages-artifact`
   + `deploy-pages`, sur `main` seulement. Prérequis : Pages activé avec « GitHub Actions » comme source
   (accord de Yann, c'est une mise en ligne). Puis lien dans le README et la page Méthode. Publie la structure
   (modèles, SQL, tests), pas les valeurs. Branche et PR dédiées.
5. Pistes proposées le 2026-11-02, pas encore lancées : indicateurs santé (`SH.DYN.MORT`, `SH.STA.MMRT`,
   `SH.XPD.CHEX.GD.ZS`), pauvreté et inégalités (`SI.POV.DDAY`, `SI.POV.GINI`), genre, climat ; bandeau
   « Quoi de neuf cette semaine » ; historique du baromètre d'accès ; fiche pays téléchargeable.

## Conventions
- Code et commentaires en français, noms de variables en anglais.
- Toute nouvelle source : colonnes explicites dans raw, un modèle stg, des tests dbt, une entrée au catalogue.
- Ne jamais présenter les données de démo (`make demo`, marquées `DEMO-SYNTHETIQUE`) comme réelles.
- Git : travailler sur une branche, PR vers `main` (merger = mettre en ligne). Puller `main` avant de commencer,
  le bot y commite les exports chaque lundi. Ne jamais commiter `.streamlit/secrets.toml`.
- PR : toujours `gh pr create --base main`, jamais vers une autre branche de feature. Si une branche dépend d'une
  autre, la rebaser sur `main` une fois la première mergée. Avant de merger, vérifier la cible
  (`gh pr view --json baseRefName`) : la PR #4 a été mergée dans une branche morte et n'est jamais arrivée en ligne.
- Nouveaux indicateurs dans `config/sources.yml` : après le merge, lancer `gh workflow run refresh.yml`, sinon les
  exports en ligne ne les contiennent qu'au lundi suivant.
- Usage de Claude transparent : trailer `Co-Authored-By: Claude` dans les commits, mention dans le README
  (section « Méthode de travail ») ; pas de ligne « 🤖 Generated with Claude Code » dans les PR.
