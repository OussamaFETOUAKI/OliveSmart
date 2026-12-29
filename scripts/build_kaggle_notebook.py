"""Build an uploadable notebook containing the actual audited source, no secret."""
import base64
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def build(include_data=True):
    payload = io.BytesIO()
    with ZipFile(payload, 'w', ZIP_DEFLATED) as z:
        for name in ['src/pipeline.py', 'src/public_data.py', 'src/multisource_data.py',
                     'scripts/export_model_bundle.py', 'application/scripts/validate_bundles.py',
                     'application/ai-worker/engine.py', 'kaggle/run_training.py']:
            z.write(ROOT / name, name)
        dataset = ROOT / 'data/multisource'
        if include_data and (dataset / 'observations_multisource.csv').is_file():
            for name in ['observations_multisource.csv', 'provenance_multisource.json', 'nasa/provenance.json']:
                z.write(dataset / name, 'data/' + name)
    raw = payload.getvalue()
    cells = []

    def cell(kind, source):
        item = {'cell_type': kind, 'metadata': {}, 'source': source.splitlines(keepends=True)}
        if kind == 'code':
            item.update(execution_count=None, outputs=[])
        cells.append(item)

    cell('markdown', '''# OliveSmart — nouvelle campagne GPU Kaggle
**Oussama FETOUAKI & Hamza RAFIK**

Configurer **Accelerator: GPU** et **Internet: On**, puis **Run All**.
Ce notebook n'affiche aucun score inventé : les tableaux ci-dessous sont produits par l'exécution.

12 sites météo marocains, NASA POWER et ERA5-Seamless via Open-Meteo, 2020–2025.
Si le dataset réel précollecté est inclus, son SHA-256 est vérifié et aucun nouveau téléchargement n'est nécessaire pour l'entraînement.
ERA5-Seamless combine certaines variables ERA5-Land et des forçages ERA5 ; ce n'est pas un export pur ERA5-Land GEE.
La cible est ETc = 0,65 × ET0 FAO-56. Aucune dose optimale terrain n'est disponible.
Les deux fournisseurs d'un même site restent dans la même partition ; ils ne sont pas des parcelles indépendantes.

Le protocole fixe les dates 70/15/15, purge les fenêtres traversantes et réserve quatre sites.
Comparaison : moyenne, persistance FAO-56, RF, XGBoost, LightGBM, hybride résiduel, LSTM, GRU, CNN-LSTM.
Trois configurations, plafonds DL 50/100/150, Early Stopping, choix par MAE validation.
Ne pas régler les paramètres après consultation du test. Pas de déclaration de validation agronomique.
''')
    cell('code', '''import subprocess, sys
subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q',
    'numpy>=1.26,<2.2', 'pandas>=2.2,<2.3', 'scipy>=1.13,<1.16',
    'scikit-learn==1.6.1', 'xgboost==3.0.2', 'lightgbm==4.6.0',
    'joblib==1.4.2', 'matplotlib>=3.9,<3.11', 'dill==0.4.1'])
import tensorflow as tf
print('TensorFlow:', tf.__version__)
print('GPU:', tf.config.list_physical_devices('GPU'))
assert tf.config.list_physical_devices('GPU'), 'Enable a GPU accelerator in Kaggle Settings.'
# Keep Kaggle's GPU-ready TensorFlow/CUDA stack. Exact versions are recorded per run.
''')
    cell('code', f'''import base64, hashlib, io, zipfile
from pathlib import Path
payload = base64.b64decode({base64.b64encode(raw).decode()!r})
assert hashlib.sha256(payload).hexdigest() == {hashlib.sha256(raw).hexdigest()!r}
PROJECT = Path('/kaggle/working/olivesmart_source')
PROJECT.mkdir(exist_ok=True)
with zipfile.ZipFile(io.BytesIO(payload)) as z:
    for name in z.namelist():
        assert not Path(name).is_absolute() and '..' not in Path(name).parts
    z.extractall(PROJECT)
print('Source payload verified:', PROJECT)
''')
    cell('markdown', '''## Entraînement réel
La collecte nécessite Internet. Une source indisponible provoque une erreur explicite.
Ne pas remplacer les données manquantes par des observations artificielles.
L'exécution peut durer plusieurs heures selon la GPU et les appels aux fournisseurs.
Les résultats intermédiaires de chaque horizon sont enregistrés dans `/kaggle/working/olivesmart_runs`.
''')
    if not include_data:
        cell('code', '''import shutil, os
matches = list(Path('/kaggle/input').rglob('observations_multisource.csv'))
assert len(matches) == 1, 'Attach the OliveSmart multisource dataset before running.'
source = matches[0].parent
(PROJECT / 'data').mkdir(exist_ok=True)
for name in ['observations_multisource.csv', 'provenance_multisource.json']:
    shutil.copyfile(source / name, PROJECT / 'data' / name)
shutil.copytree(source / 'nasa', PROJECT / 'data/nasa', dirs_exist_ok=True)
print('Using attached real dataset:', matches[0])
''')
    cell('code', '''import os, subprocess, sys
os.environ['OLIVESMART_WORK'] = '/kaggle/working/olivesmart_runs'
subprocess.check_call([sys.executable, '-u', str(PROJECT / 'kaggle/run_training.py')])
''')
    cell('code', '''import json
import pandas as pd
from IPython.display import display
RUN = sorted(Path('/kaggle/working/olivesmart_runs').iterdir())[-1]
assert (RUN / 'TRAINING_COMPLETED.json').is_file(), 'Training incomplete: inspect logs.'
summary = []
for horizon in (3, 7, 14):
    folder = RUN / 'results' / f'horizon_{horizon}j'
    scores = pd.read_csv(folder / 'comparaison.csv')
    scores.insert(0, 'horizon_days', horizon)
    summary.append(scores)
    print('Horizon', horizon, json.loads((folder / 'selection_locked.json').read_text())['chosen_on_validation'])
display(pd.concat(summary).query("split == 'test'")[['horizon_days','model','MAE','RMSE','R2','fit_s','search_s','inference_ms_sample']])
''')
    cell('code', '''import matplotlib.pyplot as plt
from IPython.display import Image, display
for horizon in (3, 7, 14):
    folder = RUN / 'results' / f'horizon_{horizon}j'
    scores = pd.read_csv(folder / 'comparaison.csv')
    view = scores[scores.split == 'test'].sort_values('MAE')
    ax = view.plot.barh(x='model', y='MAE', title=f'MAE test — horizon {horizon} jours', legend=False)
    ax.set_xlabel('mm/j'); plt.tight_layout(); plt.show()
    chosen = json.loads((folder / 'selection_locked.json').read_text())['chosen_on_validation']['regression']
    display(Image(filename=str(folder / 'regression' / f'{chosen}_test_predictions.png')))
    histories = sorted((folder / 'regression').glob('*_learning.png'))
    for family in ('LSTM', 'GRU', 'CNN-LSTM'):
        candidates = [p for p in histories if p.name.startswith(family+'_')]
        if candidates: display(Image(filename=str(candidates[0])))
''')
    cell('code', '''import shutil
archive = shutil.make_archive('/kaggle/working/OliveSmart_Kaggle_Resultats', 'zip', RUN)
print('Download:', archive)
print('Selected weights + preprocessing + manifest + inference reproduction:', RUN / 'model-registry')
print('These are new measured results. Field validation remains outstanding.')
''')
    notebook = {'nbformat': 4, 'nbformat_minor': 5, 'metadata': {
        'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
        'language_info': {'name': 'python'},
        'kaggle': {'accelerator': 'gpu', 'isInternetEnabled': True, 'language': 'python', 'sourceType': 'notebook'}},
        'cells': cells}
    for i, c in enumerate(cells):
        c['id'] = f'olivesmart-{i:02d}'
    path = ROOT / ('kaggle/OliveSmart_Kaggle_GPU.ipynb' if include_data else 'kaggle/OliveSmart_Kaggle_GPU_Light.ipynb')
    path.write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding='utf-8')
    print(path)


if __name__ == '__main__':
    build()
    build(include_data=False)
    with ZipFile(ROOT / 'kaggle/OliveSmart_Dataset.zip', 'w', ZIP_DEFLATED) as z:
        for name in ['observations_multisource.csv', 'provenance_multisource.json', 'nasa/provenance.json']:
            z.write(ROOT / 'data/multisource' / name, name)
