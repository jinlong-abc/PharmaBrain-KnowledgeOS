from gold.vector.indexer.base import BaseIndexer
from gold.vector.text_builder.compound import CompoundTextBuilder

class CompoundsIndexer(BaseIndexer):
    def __init__(self, **kwargs):
        super().__init__(CompoundTextBuilder(), **kwargs)
