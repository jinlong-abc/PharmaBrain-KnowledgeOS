from gold.vector.indexer.base import BaseIndexer
from gold.vector.text_builder.antibody import AntibodyTextBuilder

class AntibodiesIndexer(BaseIndexer):
    def __init__(self, **kwargs):
        super().__init__(AntibodyTextBuilder(), **kwargs)
