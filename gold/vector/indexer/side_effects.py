from gold.vector.indexer.base import BaseIndexer
from gold.vector.text_builder.side_effect import SideEffectTextBuilder

class SideEffectsIndexer(BaseIndexer):
    def __init__(self, **kwargs):
        super().__init__(SideEffectTextBuilder(), **kwargs)
