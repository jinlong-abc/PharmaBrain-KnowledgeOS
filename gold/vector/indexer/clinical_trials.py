from gold.vector.indexer.base import BaseIndexer
from gold.vector.text_builder.clinical_trial import ClinicalTrialTextBuilder

class ClinicalTrialsIndexer(BaseIndexer):
    def __init__(self, **kwargs):
        super().__init__(ClinicalTrialTextBuilder(), **kwargs)
