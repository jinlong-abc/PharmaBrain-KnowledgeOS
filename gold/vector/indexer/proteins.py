from gold.vector.indexer.base import BaseIndexer
from gold.vector.text_builder.protein import ProteinTextBuilder

class ProteinIndexer(BaseIndexer):
    def __init__(self, **kwargs):
        super().__init__(ProteinTextBuilder(), **kwargs)
