from gold.vector.indexer.base import BaseIndexer
from gold.vector.text_builder.go_term import GOTermTextBuilder

class GoTermsIndexer(BaseIndexer):
    def __init__(self, **kwargs):
        super().__init__(GOTermTextBuilder(), **kwargs)
