from gold.vector.indexer.base import BaseIndexer
from gold.vector.text_builder.disease import DiseaseTextBuilder

class DiseasesIndexer(BaseIndexer):
    def __init__(self, **kwargs):
        super().__init__(DiseaseTextBuilder(), **kwargs)
