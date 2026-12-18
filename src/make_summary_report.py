"""Four-page synthesis. Requires completed, genuine Colab results for all horizons."""
import argparse
import hashlib
import json
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle


MODELS = ['Baseline','RandomForest','XGBoost','LightGBM','FAO56-persistance',
          'FAO56-XGBoost','LSTM','GRU','CNN-LSTM']
GREEN=colors.HexColor('#465824')
PALE=colors.HexColor('#edf3e4')
INK=colors.HexColor('#243020')


class Report:
    def __init__(self, path):
        from matplotlib import font_manager
        regular=Path('C:/Windows/Fonts/segoeui.ttf')
        bold=Path('C:/Windows/Fonts/segoeuib.ttf')
        if not regular.exists():
            regular=Path(font_manager.findfont('DejaVu Sans'))
            bold=Path(font_manager.findfont(font_manager.FontProperties(family='DejaVu Sans',weight='bold')))
        pdfmetrics.registerFont(TTFont('ReportRegular',str(regular)))
        pdfmetrics.registerFont(TTFont('ReportBold',str(bold)))
        pdfmetrics.registerFontFamily('ReportRegular',normal='ReportRegular',bold='ReportBold',
                                     italic='ReportRegular',boldItalic='ReportBold')
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        self.c=canvas.Canvas(str(path),pagesize=A4)
        self.c.setTitle('OliveSmart - rapport comparatif des modèles')
        self.width,self.height=A4;self.margin=40;self.w=self.width-80
        self.page=0;self.y=0
    def footer(self):
        self.c.setFillColor(colors.grey);self.c.setFont('ReportRegular',8)
        self.c.drawString(self.margin,23,'ETc proxy - résultats rétrospectifs, sans validation agronomique terrain')
        self.c.drawRightString(self.width-self.margin,23,f'{self.page}/4')
    def new_page(self,title):
        if self.page:
            self.footer();self.c.showPage()
        self.page+=1;self.y=self.height-42
        self.c.setFillColor(GREEN);self.c.setFont('ReportBold',10)
        self.c.drawString(self.margin,self.y,'OLIVESMART | ÉTUDE COMPARATIVE')
        self.y-=28;self.c.setFont('ReportBold',18)
        self.c.drawString(self.margin,self.y,title);self.y-=22
    def text(self,s,size=9,leading=13,gap=8):
        style=ParagraphStyle('text',fontName='ReportRegular',fontSize=size,leading=leading,textColor=INK)
        para=Paragraph(s,style);_,h=para.wrap(self.w,800)
        if self.y-h<43:raise ValueError(f'Page {self.page}: text overflow')
        para.drawOn(self.c,self.margin,self.y-h);self.y-=h+gap
    def table(self,header,rows,widths=None,highlight=None,font=8):
        style=ParagraphStyle('head',fontName='ReportBold',fontSize=font,leading=font+2,textColor=colors.white)
        heads=[Paragraph(escape(str(h)).replace('\n','<br/>'),style) for h in header]
        t=Table([heads]+rows,colWidths=widths,repeatRows=1,hAlign='LEFT')
        commands=[('FONTNAME',(0,0),(-1,-1),'ReportRegular'),('FONTSIZE',(0,1),(-1,-1),font),
            ('LEADING',(0,1),(-1,-1),font+2),('BACKGROUND',(0,0),(-1,0),GREEN),
            ('TEXTCOLOR',(0,0),(-1,0),colors.white),('ALIGN',(0,0),(-1,-1),'LEFT'),
            ('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),4),
            ('BOTTOMPADDING',(0,0),(-1,-1),4),('LEFTPADDING',(0,0),(-1,-1),5),
            ('RIGHTPADDING',(0,0),(-1,-1),5),('LINEBELOW',(0,0),(-1,0),.6,GREEN)]
        for i in range(len(rows)):
            commands.append(('BACKGROUND',(0,i+1),(-1,i+1),PALE if i%2==0 else colors.white))
        for i in highlight or []:
            commands.extend([('BACKGROUND',(0,i+1),(-1,i+1),colors.HexColor('#dbe8c5')),
                             ('FONTNAME',(0,i+1),(-1,i+1),'ReportBold')])
        t.setStyle(TableStyle(commands));_,h=t.wrap(self.w,800)
        if self.y-h<43:raise ValueError(f'Page {self.page}: table overflow ({h:.1f} pt)')
        t.drawOn(self.c,self.margin,self.y-h);self.y-=h+10
    def image(self,path,maxheight):
        from PIL import Image
        with Image.open(path) as im:w,h=im.size
        scale=min(self.w/w,maxheight/h);dw,dh=w*scale,h*scale
        if self.y-dh<43:raise ValueError(f'Page {self.page}: image overflow')
        self.c.drawImage(str(path),self.margin+(self.w-dw)/2,self.y-dh,width=dw,height=dh)
        self.y-=dh+8
    def save(self):
        if self.page!=4:raise ValueError('Exactly four pages required')
        self.footer();self.c.save()


def build(root, output, hardware='GPU Colab', external=None, run_id='public_proxy_v1'):
    root=Path(root)
    base=root/'results'/run_id
    if not base.is_dir():raise FileNotFoundError(f'Results missing: {base}')
    tables={};chosen={};locks={};manifests={};experiments={}
    for h in [3,7,14]:
        folder=base/f'horizon_{h}j'
        done=json.loads((folder/'COMPLETED.json').read_text())
        tables[h]=pd.read_csv(folder/'comparaison.csv')
        if len(tables[h])!=36 or set(tables[h].model)!=set(MODELS):
            raise ValueError(f'Incomplete comparison for horizon {h}')
        trials=pd.read_csv(folder/'validation_trials.csv')
        for model in ['LSTM','GRU','CNN-LSTM']:
            sub=trials[trials.model==model]
            assert len(sub)==9 and set(sub.budget)=={50,100,150}
            assert (sub.epochs>0).all() and (sub.epochs<=sub.budget).all()
        chosen[h]=done['chosen_on_validation']['regression']
        locks[h]=json.loads((folder/'selection_locked.json').read_text())
        manifests[h]=pd.read_csv(folder/'partitions.csv')
        experiments[h]=json.loads((folder/'experiment_started.json').read_text())
    digest=hashlib.sha256((root/'data'/'observations_public_proxy.csv').read_bytes()).hexdigest()
    assert {e['data_sha256'] for e in experiments.values()}=={digest}
    def row(h,model,split):
        return tables[h][(tables[h].model==model)&(tables[h].split==split)].iloc[0]
    ext=None;ext_meta=None
    if external:
        external=Path(external)
        ext_meta=json.loads((external/'EXTERNAL_COMPLETED.json').read_text())
        ext=pd.read_csv(external/'external_comparison.csv')
        if ext_meta['model_checks']!=27 or not ext_meta['no_fitting'] or len(ext)!=108:
            raise ValueError('External validation is incomplete')
    report=Report(output)
    report.new_page('1. Données et protocole')
    report.text('Prévision de l’<b>ETc journalière future</b> à 3, 7 et 14 jours. '
        'Benchmark exécuté sur '+escape(hardware)+'. La cible est un proxy physique : '
        'ETc = 0,65 × ET0, avec Kc constant supposé. Elle ne représente pas une dose optimale d’irrigation mesurée.')
    report.text('<b>Données réellement intégrées.</b> NASA POWER : 13 152 journées de météo de 2020 à 2025, '
        'pour six sites régionaux marocains. Réponses brutes, unités et empreintes archivées. ' +
        ('ERA5-Seamless (ERA5-Land température/humidité et forçage ERA5) et WaPOR RET sont utilisés '
         'en validation externe sur 2 004 journées-sites de 2026, après gel des modèles ; inférence sur CPU local.' if ext is not None else
         'ERA5-Land, WaPOR et la collecte terrain ne sont pas intégrés à cette exécution.'))
    rows=[]
    for h,m in manifests.items():
        counts=m.split.value_counts();rows.append([str(h),*[str(counts[s]) for s in ['train','validation','test','independent']]])
    report.table(['Horizon (j)','Train','Validation','Test','Sites réservés'],rows,
        widths=[80,100,105,100,report.w-385])
    report.text('<b>Découpage.</b> 70/15/15 des dates uniques des quatre sites de développement ; '
        'fenêtre de 14 jours. Toutes les entrées et la cible d’un exemple restent dans le même bloc temporel. '
        'Les fenêtres traversant une frontière sont purgées, d’où les effectifs ci-dessus. '
        'Imputation et normalisation sont ajustées sur train uniquement.')
    report.text('<b>Transfert géographique.</b> Marrakech et Taounate sont entièrement exclus du réglage. '
        'Leur dernière période sert à l’évaluation géographique. Il s’agit de sites de grille météo, '
        'pas de parcelles d’oliviers mesurées, ni d’une preuve d’indépendance statistique des observations.')
    report.text('<b>Neuf modèles.</b> Moyenne train, persistance d’ETc FAO-56, Random Forest, XGBoost, '
        'LightGBM, correction résiduelle FAO-56 + XGBoost, LSTM, GRU et CNN-LSTM. '
        'Toutes les familles utilisent les mêmes exemples et les mêmes informations disponibles à l’origine.')
    report.text('<b>Réglage et sélection.</b> Trois configurations par famille apprise, portant sur trois '
        'hyperparamètres. Pour chaque DL : budgets de 50/100/150 époques, Adam, Early Stopping sur val_loss '
        '(patience 12), restauration des meilleurs poids. Au total : 81 entraînements DL. '
        'La MAE validation choisit la configuration et le candidat de chaque horizon avant ouverture du test. '
        'Le protocole est une séparation chronologique fixe, sans validation walk-forward multi-campagne.')
    report.text('<b>Référence physique simplifiée.</b> ET0 est calculée par Penman-Monteith FAO-56 '
        'sur la météo réelle. La prévision de référence conserve ETc(t) à l’échéance t+h. '
        'Aucun bilan du sol ni météo future réelle n’est utilisé comme entrée. '
        'Les horizons prévoient une valeur journalière, pas un cumul d’eau sur h jours.')
    report.new_page('2. Comparaison sur le test')
    report.text('MAE et RMSE en mm/j ; R² sans unité. Les lignes vertes indiquent le candidat '
        'choisi sur validation pour chaque horizon. RF et LightGBM utilisent le CPU ; XGBoost et DL le GPU.',size=8.5)
    rows=[];highlight=[]
    for h in [3,7,14]:
        for name in MODELS:
            r=row(h,name,'test')
            if name==chosen[h]:highlight.append(len(rows))
            rows.append([str(h),name,f'{r.MAE:.3f}',f'{r.RMSE:.3f}',f'{r.R2:.3f}',
                         f'{r.fit_s:.4g}',f'{r.inference_ms_sample:.4g}'])
    widths=[28,131,57,57,45,82,report.w-400]
    report.table(['j','Modèle','MAE','RMSE','R²','Fit retenu\nsecondes','Inférence\nms/exemple'],
        rows,widths=widths,highlight=highlight,font=7.5)
    report.text('Le temps « fit » concerne l’entraînement de la configuration retenue. Le coût complet '
        'du réglage est distinct (search_s dans les CSV) ; les courbes d’apprentissage ML ajoutent aussi des ajustements. '
        'Les budgets de calcul des familles diffèrent. La latence est la médiane de trois inférences par lot, '
        'après préchauffage, hors réseau et prétraitement ; elle ne mesure pas une requête API isolée.',size=8.5)
    report.new_page('3. Sélection et surapprentissage')
    rows=[]
    for h in [3,7,14]:
        name=chosen[h];tr=row(h,name,'train');va=row(h,name,'validation');te=row(h,name,'test');ind=row(h,name,'independent')
        entry=[str(h),name,f'{tr.MAE:.3f}',f'{va.MAE:.3f}',f'{te.MAE:.3f}',f'{ind.MAE:.3f}']
        if ext is not None:
            e=ext[(ext.horizon==h)&(ext.model==name)&(ext.reference=='wapor_ret')&(ext.cohort=='all_sites')].iloc[0]
            entry.append(f'{e.MAE:.3f}')
        rows.append(entry)
    report.table(['j','Candidat validation','MAE train','MAE val.','MAE test','MAE sites']+(['MAE ext.'] if ext is not None else []),rows,
        widths=[25,135,70,70,70,70,report.w-440] if ext is not None else [25,150,85,85,85,report.w-430],font=8)
    if ext is not None:
        report.text('Ext. : météo ERA5-Seamless et cible 0,65 × WaPOR RET, janvier-novembre 2026, '
            'six sites. Aucun ajustement ni nouveau choix de modèle sur cette cohorte. '
            'L’inférence externe est vérifiée sur 100 prédictions NASA archivées par modèle (tolérance 10⁻⁴ mm/j).',size=8)
    rf_train=row(7,'RandomForest','train').MAE;rf_val=row(7,'RandomForest','validation').MAE
    x_train=row(7,chosen[7],'train').MAE;x_val=row(7,chosen[7],'validation').MAE
    report.text(f'À 7 jours, la MAE de Random Forest passe de {rf_train:.3f} (train) à {rf_val:.3f} '
        f'(validation), contre {x_train:.3f} à {x_val:.3f} pour {escape(chosen[7])}. '
        'Le premier écart signale davantage de risque de surapprentissage. Les changements de période '
        'peuvent aussi y contribuer. Les budgets sont des maxima : Early Stopping peut arrêter un essai '
        'à budget 150 avant 50 époques.')
    dl=min([x for x in locks[7]['models']['regression'] if x['dl']],key=lambda x:x['objective'])
    report.text('Illustration : meilleure configuration DL sur validation à 7 jours, '
        f'{escape(dl["name"])} ; budget {dl["budget"]}, {dl["epochs"]} époques exécutées. '
        'Les pertes et MAE des courbes sont calculées sur la cible standardisée.',size=8.5)
    report.image(base/'horizon_7j'/'regression'/f'{dl["history"]}_learning.png',205)
    r7=row(7,chosen[7],'test')
    baseline=row(7,'FAO56-persistance','test')
    gain=100*(baseline.MAE-r7.MAE)/baseline.MAE
    report.text(f'<b>Lecture à 7 jours.</b> Le candidat {escape(chosen[7])}, choisi sur validation, '
        f'atteint une MAE test de {r7.MAE:.3f} mm/j et R² = {r7.R2:.3f}. '
        f'La variation de MAE par rapport à la persistance physique est de {-gain:+.1f} %. '
        'Ce résultat mesure la prévision du proxy ETc ; il ne démontre pas une économie d’eau.')
    report.text('Les courbes de chaque essai et les configurations testées sont fournies dans l’archive. '
        'Aucune précision, ROC ou matrice de confusion n’est présentée : cette exécution est une régression '
        'et aucun label indépendant de stress hydrique n’a été fourni.')
    report.new_page('4. Erreurs, transfert et choix')
    rows=[]
    for h in [3,7,14]:
        name=chosen[h]
        details=pd.read_csv(base/f'horizon_{h}j'/'regression'/f'predictions_{name}_test.csv')
        site_errors=pd.read_csv(base/f'horizon_{h}j'/'regression'/f'erreurs_{name}_independent.csv')
        worst=site_errors.loc[site_errors.MAE.idxmax()]
        rows.append([str(h),name,f'{np.quantile(details.absolute_error,.95):.3f}',
                     str(worst.parcel_id).replace('meteo_',''),f'{worst.MAE:.3f}'])
    report.table(['j','Candidat','P95 |erreur|\nTest (mm/j)','Site réservé\nle plus difficile','MAE de ce\nsite (mm/j)'],
        rows,widths=[25,125,105,150,report.w-405],font=8)
    report.text('Le percentile 95 décrit la queue des erreurs individuelles ; ce n’est pas une borne '
        'de confiance. Les fenêtres se chevauchent et les jours d’un même site sont corrélés. '
        'Les deux sites réservés constituent une vérification géographique limitée, '
        'pas une validation sur exploitations indépendantes.')
    if ext is not None:
        rows=[]
        for reference,label in [('era5_fao56','ERA5 + FAO56'),('wapor_ret','ERA5 / WaPOR')]:
            e=ext[(ext.horizon==7)&(ext.model==chosen[7])&(ext.reference==reference)&(ext.cohort=='all_sites')].iloc[0]
            r=ext[(ext.horizon==7)&(ext.model==chosen[7])&(ext.reference==reference)&(ext.cohort=='reserved_sites')].iloc[0]
            rows.append([label,str(int(e.n)),f'{e.MAE:.3f}',f'{e.R2:.3f}',f'{r.MAE:.3f}'])
        report.table(['Externe à 7 j','n','MAE tous','R² tous','MAE réservés'],rows,
            widths=[145,55,100,100,report.w-400],font=8)
        report.text('Les écarts externes mêlent prévision et changement de fournisseur/méthode. '
            'WaPOR RET est une référence climatique à grille grossière, pas une mesure de besoin optimal. '
            'Les délais de publication ne sont pas simulés : cette étude reste rétrospective.',size=8)
    report.image(base/'horizon_7j'/'regression'/f'{chosen[7]}_test_predictions.png',160)
    selected_val=row(7,chosen[7],'validation');gru_val=row(7,'GRU','validation');gru_test=row(7,'GRU','test')
    report.text(f'<b>Choix argumenté.</b> À 7 jours, {escape(chosen[7])} minimise la MAE validation '
        f'({selected_val.MAE:.3f}, contre {gru_val.MAE:.3f} pour GRU), avec un fit de {selected_val.fit_s:.3f} s '
        f'contre {gru_val.fit_s:.2f} s. GRU obtient une MAE test de {gru_test.MAE:.3f}, mais ce résultat '
        'ne remplace pas le choix fixé avant ouverture du test. Le transfert externe et l’écart train/validation '
        'appuient ce candidat pour le proxy ETc ; la stabilité du classement doit encore être vérifiée '
        'sur plusieurs campagnes. Le choix dépend de l’horizon.')
    report.text('<b>Portée pour OliveSmart.</b> Le benchmark permet de choisir un modèle pour la prévision '
        'de l’ETc proxy. Le choix définitif d’un moteur de recommandation d’irrigation exige des doses '
        'de référence validées, Kc et sols contextualisés, sondes, prévisions météo archivées '
        'et campagnes/parcelles terrain nouvelles. Les volumes économisés, l’effet sur le rendement '
        'et la proportion de recommandations dangereuses ne sont pas mesurés ici.',size=8.5)
    report.text('<b>Références et traçabilité.</b> NASA POWER : power.larc.nasa.gov ; '
        'FAO, Irrigation and Drainage Paper 56 : www.fao.org/4/x0490e/x0490e00.htm. '
        'ERA5-Land/ERA5 via archive-api.open-meteo.com ; FAO WaPOR v3 RET via le stockage public FAO. '
        'Énoncé OLV-3 fourni par l’utilisateur. Versions, partitions, essais, modèles et provenance '
        'sont archivés. Empreinte SHA-256 des données : '+digest[:24]+'…',size=7.8,leading=11)
    report.save()
    return {'report':str(output),'chosen_by_horizon':chosen,'data_sha256':digest}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('--output',required=True)
    p.add_argument('--hardware',default='GPU Colab');p.add_argument('--external');p.add_argument('--run-id',default='public_proxy_v1');args=p.parse_args()
    print(json.dumps(build(args.root,args.output,args.hardware,args.external,args.run_id),ensure_ascii=False,indent=2))
