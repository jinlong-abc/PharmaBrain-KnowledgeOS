from gold.vector.indexer.base import BaseIndexer
from gold.vector.text_builder.pathway import PathwayTextBuilder

class PathwaysIndexer(BaseIndexer):
    def __init__(self, **kwargs):
        super().__init__(PathwayTextBuilder(), **kwargs)
