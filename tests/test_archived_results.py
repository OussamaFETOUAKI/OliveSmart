"""Scientific-artifact integrity checks, without retraining or loading executable model files."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from verify_results import verify


class ArchivedResultsTests(unittest.TestCase):
    def test_frozen_artifacts_and_recomputed_scores(self):
        result=verify()
        self.assertEqual(result['models_verified'],3)
        self.assertEqual(result['archived_model_checks'],27)
        self.assertEqual(result['dl_trials'],81)
        self.assertEqual(result['prediction_tables_recalculated'],54)


    def test_notebook_is_self_contained_and_archive_mode(self):
        import nbformat
        root=Path(__file__).resolve().parents[1]
        notebook=nbformat.read(root/'notebook/OliveSmart_Irrigation_FETOUAKI_RAFIK.ipynb',as_version=4)
        nbformat.validate(notebook)
        self.assertEqual(len(notebook.cells),30)
        self.assertIn('RUN_TRAINING = False',notebook.cells[1].source)
        self.assertIn('PAYLOAD =',notebook.cells[2].source)
        self.assertFalse(any(o.output_type=='error' for c in notebook.cells if c.cell_type=='code' for o in c.outputs))
