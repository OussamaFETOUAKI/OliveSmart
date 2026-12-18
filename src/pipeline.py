"""OliveSmart: chronological, grouped, validation-selected benchmark.

No raw-dataset schema or scientific target is guessed. Read the notebook data contract.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import random
import time
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import (accuracy_score, average_precision_score,
    confusion_matrix, f1_score, log_loss, mean_absolute_error,
    mean_squared_error, precision_score, r2_score, recall_score,
    roc_auc_score, roc_curve)
from sklearn.preprocessing import LabelEncoder, StandardScaler


def save_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False,
        default=str, allow_nan=False), encoding="utf-8")


def gpu_setup(required=True):
    import tensorflow as tf
    gpus = tf.config.list_physical_devices("GPU")
    if required and not gpus:
        raise RuntimeError("GPU absent. Colab : Exécution > Modifier le type d'exécution > GPU T4.")
    for gpu in gpus:
        tf.config.experimental.set_memory_growth(gpu, True)
    return tf, [str(g) for g in gpus]


def validate_data(cfg):
    p = Path(cfg["data_path"])
    if not p.is_file():
        raise FileNotFoundError(f"Données réelles absentes : {p}. Voir le contrat du notebook.")
    df = pd.read_csv(p)
    tasks = cfg.get("tasks", {})
    if not tasks or not set(tasks) <= {"regression", "classification"}:
        raise ValueError("Configurer tasks, p.ex. {'regression':'irrigation_mm'} avec une cible documentée.")
    features = cfg.get("features", [])
    if not features or len(set(features)) != len(features):
        raise ValueError("Renseigner une liste explicite de variables numériques sans doublons.")
    reserved = {"date", "parcel_id", "entity_id", "source", *tasks.values()}
    if set(features) & reserved:
        raise ValueError("Les identifiants, sources, dates et cibles ne sont pas des prédicteurs.")
    needed = reserved | set(features)
    physical = cfg.get("fao56_column")
    if cfg.get("require_physical_baseline") and ("regression" not in tasks or not physical):
        raise ValueError("OLV-3 : cible de régression et prévision FAO-56 requises.")
    if physical:
        needed.add(physical)
        if not cfg.get("fao56_documentation", "").strip():
            raise ValueError("Documenter la baseline FAO-56 : ET0, Kc, pluie efficace, bilan du sol, horizon et date de disponibilité.")
    if not needed <= set(df):
        raise ValueError(f"Colonnes manquantes : {sorted(needed-set(df))}")
    for task in tasks:
        if not cfg.get("target_documentation", {}).get(task, "").strip():
            raise ValueError(f"Documenter l'origine, l'unité et le sens de la cible {task}.")
    for col in ["entity_id", "parcel_id", "source", "date"]:
        if df[col].isna().any():
            raise ValueError(f"Identifiant/date absent : {col}")
    for col in ["entity_id", "parcel_id", "source"]:
        df[col] = df[col].astype(str)
    df["date"] = pd.to_datetime(df.date, utc=True, errors="raise")
    if df.duplicated(["entity_id", "date"]).any():
        raise ValueError("Doublons entity_id/date : résoudre les réplicats dans les données sources.")
    if (df.groupby("entity_id").parcel_id.nunique() > 1).any():
        raise ValueError("Un même entity_id apparaît dans plusieurs parcelles.")
    if (df.groupby("entity_id").source.nunique() > 1).any():
        raise ValueError("Chaque entité doit avoir une source terrain unique.")
    sources = set(df.source)
    if not sources <= set(cfg.get("source_urls", {})):
        raise ValueError(f"Sources non documentées : {sources-set(cfg.get('source_urls', {}))}")
    if len(sources) > 1 and not cfg.get("pooling_justification", "").strip():
        raise ValueError("Justifier la comparabilité des cibles, unités et variables avant de fusionner les sources.")
    for col in features:
        df[col] = pd.to_numeric(df[col], errors="raise").replace([np.inf, -np.inf], np.nan)
    if physical:
        df[physical] = pd.to_numeric(df[physical], errors="raise")
        if not np.isfinite(df[physical]).all():
            raise ValueError("Prévision FAO-56 manquante/infinie : ne pas imputer cette référence physique.")
    for col in tasks.values():
        if pd.api.types.is_numeric_dtype(df[col]):
            if np.isinf(df[col].dropna().to_numpy()).any():
                raise ValueError(f"Cible infinie : {col}")
    if "regression" in tasks:
        df[tasks["regression"]] = pd.to_numeric(df[tasks["regression"]], errors="raise")
    df = df.sort_values(["entity_id", "date"]).reset_index(drop=True)
    held = set(map(str, cfg.get("independent_parcels", [])))
    if not held or not held < set(df.parcel_id):
        raise ValueError("Désigner au moins une parcelle réelle indépendante et conserver des parcelles de développement.")
    if held - set(df.parcel_id):
        raise ValueError("Parcelles indépendantes absentes.")
    if int(cfg["window"]) < 2 or int(cfg["horizon_steps"]) < 1:
        raise ValueError("window >= 2 et horizon_steps >= 1 requis.")
    if cfg.get("max_gap_days", 0) <= 0:
        raise ValueError("Définir le plus grand intervalle admissible entre observations.")
    return df, hashlib.sha256(p.read_bytes()).hexdigest()


def chronological_samples(df, cfg):
    """Split unique dates once; purge windows spanning any boundary.

    Every target and every input of a sample are in a single temporal block.
    Independent parcels contribute no statistics to development preprocessing.
    """
    held = set(map(str, cfg["independent_parcels"]))
    dates = np.sort(df.loc[~df.parcel_id.isin(held), "date"].unique())
    n = len(dates)
    a, b = int(n * .70), int(n * .85)
    if min(a, b-a, n-b) < cfg["window"] + cfg["horizon_steps"]:
        raise ValueError(f"{n} dates : blocs trop courts pour window={cfg['window']} et horizon={cfg['horizon_steps']}. "
                         "Collecter davantage de dates ou justifier une fenêtre plus courte ; aucune duplication artificielle.")
    cut1, cut2, last = pd.Timestamp(dates[a]), pd.Timestamp(dates[b]), pd.Timestamp(dates[-1])
    def block(date):
        return "train" if date < cut1 else "validation" if date < cut2 else "test"
    records, xs, targets = [], [], {t: [] for t in cfg["tasks"]}
    w, h = int(cfg["window"]), int(cfg["horizon_steps"])
    for entity, g in df.groupby("entity_id", sort=True):
        g = g.sort_values("date").reset_index(drop=True)
        independent = str(g.parcel_id.iloc[0]) in held
        for origin in range(w-1, len(g)-h):
            target_i = origin+h
            rows = g.iloc[origin-w+1:target_i+1]
            first, issue, target_date = rows.date.iloc[0], g.date.iloc[origin], g.date.iloc[target_i]
            if rows.date.diff().dt.total_seconds().dropna().max() > cfg["max_gap_days"]*86400:
                continue
            # Fully disjoint temporal blocks, including label horizon.
            if block(first) != block(target_date) or target_date > last:
                continue
            split = "independent" if independent else block(target_date)
            if independent and block(target_date) != "test":
                continue
            vals = {t:g[c].iloc[target_i] for t,c in cfg["tasks"].items()}
            if any(pd.isna(v) for v in vals.values()):
                continue  # No imputation of the target.
            meta = {"sample_id":len(xs), "entity_id":entity, "parcel_id":g.parcel_id.iloc[0],
                    "source":g.source.iloc[0], "start":first, "origin":issue,
                    "target_date":target_date, "split":split,
                    "horizon_days":(target_date-issue).total_seconds()/86400}
            physical = cfg.get("fao56_column")
            if physical:
                meta["fao56_forecast"] = float(g[physical].iloc[origin])
            xs.append(g.iloc[origin-w+1:origin+1][cfg["features"]].to_numpy(dtype=float))
            records.append(meta)
            for t in targets:
                targets[t].append(vals[t])
    manifest = pd.DataFrame(records)
    if manifest.empty or set(manifest.split) != {"train", "validation", "test", "independent"}:
        raise ValueError("Une partition est vide après purge. Revoir couverture temporelle et parcelles, sans modifier le split selon les scores.")
    for split in ["train", "validation", "test", "independent"]:
        if (manifest.split == split).sum() < 2:
            raise ValueError(f"Partition {split} insuffisante pour évaluer.")
    bounds = {"train_dates":a, "validation_dates":b-a, "test_dates":n-b,
              "validation_start":cut1, "test_start":cut2, "end":last,
              "note":"70/15/15 des dates uniques ; effectifs après purge exportés séparément."}
    return np.asarray(xs), {t:np.asarray(y) for t,y in targets.items()}, manifest, bounds


def preprocess(X, manifest, cfg, out):
    tr = (manifest.split == "train").to_numpy()
    if np.isnan(X[tr]).all(axis=(0,1)).any():
        raise ValueError("Une variable est entièrement manquante sur train : la retirer avec justification.")
    imputer = SimpleImputer(strategy="median", add_indicator=True)
    scaler = StandardScaler()
    shape = X.shape
    # Fit on train only. Imputation never accesses future rows or labels.
    train_flat = X[tr].reshape(-1, shape[-1])
    scaler.fit(imputer.fit_transform(train_flat))
    values = scaler.transform(imputer.transform(X.reshape(-1,shape[-1])))
    values = values.reshape(shape[0], shape[1], -1).astype(np.float32)
    joblib.dump({"imputer":imputer,"scaler":scaler,"features":cfg["features"]}, out/"preprocessing.joblib")
    return values


def metrics(task, y, pred, proba=None):
    if task == "regression":
        return {"MAE":float(mean_absolute_error(y,pred)),
                "RMSE":float(np.sqrt(mean_squared_error(y,pred))),
                "R2":float(r2_score(y,pred))}
    values = {"Accuracy":float(accuracy_score(y,pred)),
              "Precision_macro":float(precision_score(y,pred,average="macro",zero_division=0)),
              "Recall_macro":float(recall_score(y,pred,average="macro",zero_division=0)),
              "F1_macro":float(f1_score(y,pred,average="macro",zero_division=0))}
    if proba is not None:
        try:
            values["ROC_AUC"] = float(roc_auc_score(y,proba[:,1]) if proba.shape[1]==2
                else roc_auc_score(y,proba,labels=np.arange(proba.shape[1]),multi_class="ovr",average="macro"))
        except ValueError:
            values["ROC_AUC"] = None  # e.g. a class absent in an independent cohort.
    return values


def selection_loss(task, y, pred, proba=None):
    return mean_absolute_error(y,pred) if task == "regression" else -f1_score(y,pred,average="macro",zero_division=0)


def ml_model(name, task, hp, seed, cuda):
    cls = task == "classification"
    if name in ["FAO56", "FAO56-persistance"]:
        return PhysicalBaseline()
    if name == "FAO56-XGBoost":
        return ResidualModel(ml_model("XGBoost", task, hp, seed, cuda))
    if name == "Baseline":
        return DummyClassifier(strategy="prior") if cls else DummyRegressor(strategy="mean")
    if name == "RandomForest":
        return (RandomForestClassifier if cls else RandomForestRegressor)(
            **hp,random_state=seed,n_jobs=-1)
    if name == "XGBoost":
        from xgboost import XGBClassifier, XGBRegressor
        return (XGBClassifier if cls else XGBRegressor)(
            **hp,random_state=seed,n_jobs=2,tree_method="hist",device="cuda" if cuda else "cpu")
    if name == "LightGBM":
        from lightgbm import LGBMClassifier, LGBMRegressor
        # Official PyPI wheel: CPU. Do not pretend it has a CUDA build.
        return (LGBMClassifier if cls else LGBMRegressor)(
            **hp,random_state=seed,n_jobs=2,verbosity=-1,deterministic=True,force_col_wise=True)
    raise ValueError(name)


class PhysicalBaseline:
    """Last unscaled tabular column is an origin-available FAO-56 forecast."""
    def fit(self, X, y):
        return self
    def predict(self, X):
        return X[:, -1].copy()


class ResidualModel:
    def __init__(self, estimator):
        self.estimator = estimator
    def fit(self, X, y):
        self.estimator.fit(X, y-X[:, -1])
        return self
    def predict(self, X):
        return X[:, -1] + self.estimator.predict(X)


ML_GRID = {
    "Baseline":[{}],
    "RandomForest":[dict(n_estimators=200,max_depth=8,min_samples_leaf=2),
                    dict(n_estimators=400,max_depth=16,min_samples_leaf=4),
                    dict(n_estimators=300,max_depth=None,min_samples_leaf=8)],
    "XGBoost":[dict(n_estimators=200,max_depth=3,learning_rate=.03),
               dict(n_estimators=400,max_depth=5,learning_rate=.05),
               dict(n_estimators=300,max_depth=7,learning_rate=.1)],
    "LightGBM":[dict(n_estimators=200,num_leaves=15,learning_rate=.03),
                dict(n_estimators=400,num_leaves=31,learning_rate=.05),
                dict(n_estimators=300,num_leaves=63,learning_rate=.1)]}
DL_GRID = [dict(units=32,dropout=.1,learning_rate=.001),
           dict(units=64,dropout=.2,learning_rate=.0005),
           dict(units=128,dropout=.3,learning_rate=.0001)]


def build_dl(tf, name, task, input_shape, nclasses, hp):
    layers = tf.keras.layers
    inputs = layers.Input(shape=input_shape)
    x = inputs
    if name == "CNN-LSTM":
        x = layers.Conv1D(32,3,padding="causal",activation="relu")(x)
    rnn = layers.GRU if name == "GRU" else layers.LSTM
    x = rnn(hp["units"],recurrent_dropout=0.,dropout=0.)(x)
    x = layers.Dropout(hp["dropout"])(x)
    x = layers.Dense(32,activation="relu")(x)
    outputs = layers.Dense(nclasses if task=="classification" else 1,
        activation="softmax" if task=="classification" else None,dtype="float32")(x)
    model = tf.keras.Model(inputs,outputs)
    model.compile(optimizer=tf.keras.optimizers.Adam(hp["learning_rate"]),
        loss="sparse_categorical_crossentropy" if task=="classification" else "mse",
        metrics=["accuracy"] if task=="classification" else ["mae"])
    return model


def model_predict(model, X, task, dl=False, scale=None):
    if dl:
        raw = model.predict(X,verbose=0,batch_size=256)
        if task == "classification":
            return raw.argmax(axis=1), raw
        return scale.inverse_transform(raw).ravel(), None
    if task == "classification":
        proba = model.predict_proba(X)
        return np.argmax(proba,axis=1), proba
    return model.predict(X).ravel(), None


def make_plots(out, name, task, y, pred, prob, meta, classes):
    safe = name.replace("/","_")
    if task == "classification":
        cm = confusion_matrix(y,pred,labels=np.arange(len(classes)))
        fig,ax = plt.subplots(figsize=(6,5))
        ax.imshow(cm,cmap="Greens")
        ax.set(xticks=range(len(classes)),yticks=range(len(classes)),
               xticklabels=classes,yticklabels=classes,xlabel="Prédit",ylabel="Réel",title=name)
        for i in range(len(classes)):
            for j in range(len(classes)):
                ax.text(j,i,str(cm[i,j]),ha="center",va="center")
        fig.tight_layout(); fig.savefig(out/f"{safe}_confusion.png",dpi=150); plt.close(fig)
        pd.DataFrame(cm,index=classes,columns=classes).to_csv(out/f"{safe}_confusion.csv")
        fig,ax = plt.subplots(figsize=(6,5))
        for k, label in enumerate(classes):
            binary = (y==k).astype(int)
            if len(np.unique(binary))==2:
                fpr,tpr,_ = roc_curve(binary,prob[:,k])
                ax.plot(fpr,tpr,label=f"{label}, AUC={roc_auc_score(binary,prob[:,k]):.3f}")
        ax.plot([0,1],[0,1],"k--"); ax.set(xlabel="FPR",ylabel="TPR",title=f"ROC OvR : {name}")
        if ax.get_legend_handles_labels()[0]: ax.legend()
        fig.tight_layout(); fig.savefig(out/f"{safe}_roc.png",dpi=150); plt.close(fig)
    else:
        fig,axes = plt.subplots(1,2,figsize=(11,4))
        axes[0].scatter(y,pred,s=12,alpha=.5)
        lo,hi=min(min(y),min(pred)),max(max(y),max(pred))
        axes[0].plot([lo,hi],[lo,hi],"k--")
        axes[0].set(xlabel="Réel",ylabel="Prédit",title=name)
        temp=meta[["target_date"]].copy();temp["reel"]=y;temp["predit"]=pred
        series=temp.groupby("target_date")[["reel","predit"]].mean()
        axes[1].plot(series.index,series.reel,label="Réel")
        axes[1].plot(series.index,series.predit,label="Prédit")
        axes[1].set(title="Moyennes par date",ylabel="Unité de la cible");axes[1].legend()
        fig.autofmt_xdate();fig.tight_layout();fig.savefig(out/f"{safe}_predictions.png",dpi=150);plt.close(fig)


def learning_plot(out, name, history):
    pd.DataFrame(history).to_csv(out/f"{name}_history.csv",index=False)
    pairs=[("loss","val_loss"),("accuracy","val_accuracy")] if "accuracy" in history else [("loss","val_loss"),("mae","val_mae")]
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    for ax,(a,b) in zip(axes,pairs):
        if a in history:
            ax.plot(np.arange(1,len(history[a])+1),history[a],label="train")
            ax.plot(np.arange(1,len(history[b])+1),history[b],label="validation")
        ax.set(xlabel="Époque",ylabel=a);ax.legend()
    fig.tight_layout();fig.savefig(out/f"{name}_learning.png",dpi=150);plt.close(fig)


def report_pdf(out, cfg, table, trials, manifest, best):
    """Four fixed pages; generated only after genuine measurements exist."""
    import textwrap
    def page(title, paragraphs):
        fig=plt.figure(figsize=(8.27,11.69));fig.text(.08,.94,title,fontsize=17,weight="bold")
        yy=.88
        for paragraph in paragraphs:
            lines=textwrap.wrap(str(paragraph),95,break_long_words=False)
            fig.text(.08,yy,"\n".join(lines),fontsize=10,va="top",linespacing=1.6)
            yy-=.023*len(lines)+.035
        return fig
    with PdfPages(out/"rapport_4_pages.pdf") as pdf:
        scope = ("MODE PUBLIC PROXY : météo NASA POWER réelle, sites de grilles et Kc supposé. "
            "Pas de données terrain, ni dose optimale, ni validation sur des parcelles réelles. "
            "ERA5-Land et WaPOR ne sont pas intégrés dans cette exécution." if cfg.get('data_mode')=='public_proxy'
            else "MODE TERRAIN : vérifier la provenance, les unités et la disponibilité des prédicteurs.")
        units_label = 'Sites météo retenus à part' if cfg.get('data_mode')=='public_proxy' else 'Parcelles indépendantes'
        fig=page("OliveSmart | 1. Données et protocole",[
            scope,
            f"Tâches : {cfg['tasks']}. Cibles : {cfg['target_documentation']}",
            f"Sources réellement présentes : {sorted(manifest.source.unique())}. Sources autorisées : {cfg['source_urls']}",
            f"Fenêtre : {cfg['window']} observations ; horizon : {cfg['horizon_steps']} pas. Pas temporel maximal : {cfg['max_gap_days']} jours.",
            "Découpage unique 70/15/15 des dates de développement. Fenêtres traversant les frontières purgées ; effectifs non nécessairement 70/15/15 après purge. Prétraitement ajusté sur train uniquement.",
            f"Effectifs : {manifest.split.value_counts().to_dict()}. {units_label} : {cfg['independent_parcels']}. Exclus du réglage et du choix du modèle.",
            "Choix sur validation : MAE minimale en régression ; F1 macro maximal en classification. Les scores test ne servent pas au réglage."
        ]);pdf.savefig(fig);plt.close(fig)
        fig=page("OliveSmart | 2. Comparaison finale",[
            f"Modèles choisis sur validation avant ouverture du test : {best}",
            "Tableau ci-dessous : test uniquement. Temps d'entraînement du modèle retenu ; coût total de recherche dans comparaison.csv. Latence : médiane de 3 inférences par lot après préchauffage, sans prétraitement ni réseau."])
        cols=[c for c in ["task","model","MAE","RMSE","R2","Accuracy","F1_macro","fit_s","inference_ms_sample"] if c in table]
        rows=table.loc[table.split=="test",cols].copy()
        for c in rows.select_dtypes(include="number"): rows[c]=rows[c].map(lambda v:f"{v:.3f}")
        ax=fig.add_axes([.05,.10,.90,.64]);ax.axis("off")
        tab=ax.table(cellText=rows.fillna("").values,colLabels=cols,loc="upper center",cellLoc="center")
        tab.auto_set_font_size(False);tab.set_fontsize(7);tab.scale(1,1.7)
        pdf.savefig(fig);plt.close(fig)
        lines=[]
        for task in cfg["tasks"]:
            col="MAE" if task=="regression" else "F1_macro"
            sub=table[(table.task==task)&table.split.isin(["train","validation"])]
            pivot=sub.pivot(index="model",columns="split",values=col)
            for name,row in pivot.iterrows():
                lines.append(f"{task} / {name} : train={row['train']:.4f}, validation={row['validation']:.4f} ({col}).")
        fig=page("OliveSmart | 3. Surapprentissage et erreurs",[
            "Écarts train/validation (évaluation sans dropout) ; les courbes détaillées et le nombre d'époques réellement exécutées sont exportés.",
            "\n".join(lines[:14]),
            "Les fichiers erreurs_*.csv détaillent les erreurs par parcelle/source et les plus fortes erreurs individuelles. Les métriques de classification peuvent être indéfinies si une classe est absente ; elles restent vides, sans valeur inventée."])
        pdf.savefig(fig);plt.close(fig)
        lines=[]
        for task,name in best.items():
            row=table[(table.task==task)&(table.model==name)&(table.split=="independent")].iloc[0]
            metric="MAE" if task=="regression" else "F1_macro"
            lines.append(f"{task} : candidat {name} sélectionné sur validation ; {units_label.lower()} : {metric}={row[metric]:.4f}, n={int(row['n'])}.")
        fig=page("OliveSmart | 4. Choix et limites",lines+[
            scope,
            "Le meilleur score de validation définit le candidat de ce benchmark. La cohorte indépendante teste le transfert, sans servir à retoucher les hyperparamètres. En mode proxy, cela ne démontre pas la généralisation à des parcelles d'oliviers. Comparer aussi latence, coût et stabilité entre campagnes avant intégration.",
            "Les traitements hydriques expérimentaux ne sont pas des labels de dose optimale. Une cible FAO-56 synthétique mesure l'imitation de la formule, pas l'efficacité agronomique. Aucun volume économisé ni effet sur le rendement n'est démontré par ce benchmark.",
            "L'horizon est exprimé en pas d'observation. Pour des horizons de 3/7/14 jours, construire des séries régulières et définir des cibles propres à chaque horizon. Les répétitions par arbre et fenêtres chevauchantes ne sont pas des parcelles indépendantes.",
            "Échantillon limité : le classement d'une seule séparation reste incertain. Vérifier sur plusieurs campagnes et sous supervision agronomique. Les archives contiennent configuration, empreinte des données, partitions et versions pour reproduction."])
        pdf.savefig(fig);plt.close(fig)


def run(cfg):
    if sorted(cfg.get("epoch_budgets", [])) != [50,100,150]:
        raise ValueError("Budgets DL requis : 50, 100, 150.")
    if cfg.get("dl_trials") != 3 or cfg.get("ml_trials") != 3:
        raise ValueError("Ce protocole attend trois essais documentés par famille.")
    out=Path(cfg["output_dir"]);out.mkdir(parents=True,exist_ok=True)
    # Refuse overwriting an existing benchmark/test evaluation.
    marker=out/"experiment_started.json"
    if marker.exists():
        raise FileExistsError("Ce dossier contient déjà une expérience. Choisir un nouveau output_dir.")
    df,sha=validate_data(cfg)
    Xraw,ys,manifest,bounds=chronological_samples(df,cfg)
    # EDA describes all partitions; it must not be used to tune using test.
    df.groupby("source").agg(observations=("entity_id","size"),entites=("entity_id","nunique"),
        parcelles=("parcel_id","nunique"),debut=("date","min"),fin=("date","max")).to_csv(out/"inventory.csv")
    df[cfg["features"]].isna().mean().to_csv(out/"missing_fraction.csv")
    manifest.to_csv(out/"partitions.csv",index=False);save_json(out/"split_bounds.json",bounds)
    X=preprocess(Xraw,manifest,cfg,out)
    tf,gpus=gpu_setup(cfg.get("require_gpu",True))
    seed=int(cfg["seed"]);random.seed(seed);np.random.seed(seed);tf.keras.utils.set_random_seed(seed)
    tf.config.experimental.enable_op_determinism()
    versions={p:importlib.metadata.version(p) for p in ["numpy","pandas","scikit-learn","tensorflow","xgboost","lightgbm","matplotlib"]}
    save_json(marker,{"data_sha256":sha,"versions":versions,"gpu":gpus,"python":platform.python_version(),"config":cfg})
    masks={s:(manifest.split==s).to_numpy() for s in ["train","validation","test","independent"]}
    physical = manifest.get("fao56_forecast")
    if physical is not None:
        # Same origin-known physical information is supplied to every learned model.
        ps = StandardScaler().fit(physical.to_numpy()[masks['train']].reshape(-1,1))
        pz = ps.transform(physical.to_numpy().reshape(-1,1)).astype(np.float32)
        X=np.concatenate([X,np.repeat(pz[:,None,:],X.shape[1],axis=1)],axis=2)
        joblib.dump(ps,out/'physical_scaler.joblib')
    flat=X.reshape(len(X),-1)
    if physical is not None:
        flat=np.column_stack([flat,physical.to_numpy()])
    comparison=[];all_trials=[];chosen={};locked=[]
    for task,yraw in ys.items():
        taskout=out/task;taskout.mkdir(exist_ok=True)
        classes=[];encoder=None;scale=None
        if task=="classification":
            encoder=LabelEncoder().fit(yraw[masks["train"]].astype(str));classes=encoder.classes_.tolist()
            if len(classes)<2: raise ValueError("Classification : moins de deux classes sur train.")
            for s in masks:
                unknown=set(yraw[masks[s]].astype(str))-set(classes)
                if unknown: raise ValueError(f"Classes absentes du train en {s} : {unknown}")
            y=encoder.transform(yraw.astype(str))
            joblib.dump(encoder,taskout/"label_encoder.joblib")
        else:
            y=yraw.astype(float)
            scale=StandardScaler().fit(y[masks["train"]].reshape(-1,1))
            joblib.dump(scale,taskout/"target_scaler.joblib")
        yt = y if task=="classification" else scale.transform(y.reshape(-1,1)).ravel()
        train=masks["train"];val=masks["validation"]
        registry=[]
        grids=dict(ML_GRID)
        if task == 'regression' and physical is not None:
            grids['FAO56-persistance' if cfg.get('data_mode')=='public_proxy' else 'FAO56']=[{}]
            grids['FAO56-XGBoost']=ML_GRID['XGBoost']
        for name,grid in grids.items():
            best=None;total=0.
            for trial,hp in enumerate(grid):
                model=ml_model(name,task,hp,seed,bool(gpus))
                start=time.perf_counter();model.fit(flat[train],y[train]);duration=time.perf_counter()-start;total+=duration
                pred,proba=model_predict(model,flat[val],task)
                loss=selection_loss(task,y[val],pred,proba)
                all_trials.append(dict(task=task,model=name,trial=trial,budget=None,epochs=None,
                    fit_s=duration,validation_objective=float(loss),hyperparameters=json.dumps(hp)))
                if best is None or loss<best[0]: best=(loss,model,hp,duration)
            loss,model,hp,duration=best
            joblib.dump(model,taskout/f"{name}.joblib")
            registry.append(dict(name=name,model=model,dl=False,fit_s=duration,search_s=total,
                hp=hp,budget=None,epochs=None,objective=float(loss)))
            if name not in ["Baseline", "FAO56", "FAO56-persistance"]:
                curve=[]
                # Prefixes follow time globally across all entities, not row order.
                order=np.flatnonzero(train)[np.argsort(manifest.loc[train,"origin"].to_numpy())]
                for frac in [.33,.66,1.]:
                    ids=order[:max(2,int(len(order)*frac))]
                    if task=="classification" and set(y[ids])!=set(y[train]): continue
                    small=model if frac==1. else ml_model(name,task,hp,seed,bool(gpus))
                    if frac<1.: small.fit(flat[ids],y[ids])
                    pt,bt=model_predict(small,flat[ids],task);pv,bv=model_predict(small,flat[val],task)
                    curve.append(dict(n=len(ids),train=selection_loss(task,y[ids],pt,bt),
                                      validation=selection_loss(task,y[val],pv,bv)))
                pd.DataFrame(curve).to_csv(taskout/f"{name}_learning.csv",index=False)
                fig,ax=plt.subplots(figsize=(6,4));ax.plot([r['n'] for r in curve],[r['train'] for r in curve],label="train")
                ax.plot([r['n'] for r in curve],[r['validation'] for r in curve],label="validation")
                ax.set(xlabel="Exemples train (préfixe temporel)",ylabel="MAE / -F1 macro",title=name);ax.legend()
                fig.tight_layout();fig.savefig(taskout/f"{name}_learning.png",dpi=150);plt.close(fig)
        for name in ["LSTM","GRU","CNN-LSTM"]:
            best_loss=np.inf;best_info=None;total=0.
            best_path=taskout/f"{name}.keras"
            for budget in cfg["epoch_budgets"]:
                for trial,hp in enumerate(DL_GRID):
                    tf.keras.backend.clear_session();tf.keras.utils.set_random_seed(seed+trial)
                    model=build_dl(tf,name,task,X.shape[1:],len(classes),hp)
                    callbacks=[tf.keras.callbacks.EarlyStopping(monitor="val_loss",patience=cfg["patience"],restore_best_weights=True),
                               tf.keras.callbacks.TerminateOnNaN()]
                    start=time.perf_counter()
                    hist=model.fit(X[train],yt[train],validation_data=(X[val],yt[val]),epochs=int(budget),
                        batch_size=32,shuffle=False,callbacks=callbacks,verbose=2).history
                    duration=time.perf_counter()-start;total+=duration
                    pred,prob=model_predict(model,X[val],task,True,scale)
                    loss=selection_loss(task,y[val],pred,prob)
                    run_name=f"{name}_e{budget}_t{trial}"
                    learning_plot(taskout,run_name,hist)
                    all_trials.append(dict(task=task,model=name,trial=trial,budget=budget,epochs=len(hist['loss']),
                        fit_s=duration,validation_objective=float(loss),hyperparameters=json.dumps(hp)))
                    if loss<best_loss:
                        best_loss=loss;model.save(best_path)
                        best_info=dict(name=name,dl=True,fit_s=duration,hp=hp,budget=budget,
                            epochs=len(hist['loss']),objective=float(loss),history=run_name)
            if best_info is None: raise RuntimeError(f"Aucun entraînement DL valide : {name}")
            best_info['model']=tf.keras.models.load_model(best_path);best_info['search_s']=total
            registry.append(best_info)
        chosen[task]=min(registry,key=lambda r:r['objective'])['name']
        locked.append((task,registry,y,classes,scale))
        pd.DataFrame(all_trials).to_csv(out/"validation_trials.csv",index=False)
    # Freeze model choices for all tasks before the first test/independent inference.
    save_json(out/"selection_locked.json",{"chosen_on_validation":chosen,
        "models":{t:[{k:v for k,v in r.items() if k!='model'} for r in rs] for t,rs,_,_,_ in locked}})
    for task,registry,y,classes,scale in locked:
        taskout=out/task
        for item in registry:
            name,model,dl=item['name'],item['model'],item['dl']
            for split,mask in masks.items():
                data=X[mask] if dl else flat[mask]
                model_predict(model,data[:min(32,len(data))],task,dl,scale) # warmup
                times=[]
                for _ in range(3):
                    start=time.perf_counter();pred,prob=model_predict(model,data,task,dl,scale)
                    times.append(time.perf_counter()-start)
                scores=metrics(task,y[mask],pred,prob)
                comparison.append(dict(task=task,model=name,split=split,n=int(mask.sum()),
                    fit_s=item['fit_s'],search_s=item['search_s'],budget=item['budget'],epochs=item['epochs'],
                    inference_ms_sample=1000*np.median(times)/mask.sum(),**scores))
                if split in ["test","independent"]:
                    meta=manifest.loc[mask].reset_index(drop=True)
                    details=meta.copy();details['actual']=y[mask];details['predicted']=pred
                    if task=="regression": details['absolute_error']=np.abs(y[mask]-pred)
                    else:
                        details['correct']=y[mask]==pred
                        for k,label in enumerate(classes):details[f"p_{label}"]=prob[:,k]
                    details.to_csv(taskout/f"predictions_{name}_{split}.csv",index=False)
                    errors=[]
                    for keys,sub in details.groupby(["source","parcel_id"]):
                        ix=sub.index.to_numpy()
                        errors.append(dict(source=keys[0],parcel_id=keys[1],n=len(ix),
                            **metrics(task,y[mask][ix],pred[ix],prob[ix] if prob is not None else None)))
                    pd.DataFrame(errors).to_csv(taskout/f"erreurs_{name}_{split}.csv",index=False)
                    make_plots(taskout,f"{name}_{split}",task,y[mask],pred,prob,meta,classes)
    table=pd.DataFrame(comparison);table.to_csv(out/"comparaison.csv",index=False)
    report_pdf(out,cfg,table,pd.DataFrame(all_trials),manifest,chosen)
    save_json(out/"COMPLETED.json",{"chosen_on_validation":chosen,"rows":len(table)})
    print(table.loc[table.split.isin(['test','independent'])].to_string(index=False))
    return table


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument("config")
    args=parser.parse_args()
    run(json.loads(Path(args.config).read_text(encoding="utf-8")))
