from gold.vector.indexer.base import BaseIndexer
from gold.vector.text_builder.variant import VariantTextBuilder

class VariantsIndexer(BaseIndexer):
    def __init__(self, **kwargs):
        super().__init__(VariantTextBuilder(), **kwargs)
