from gold.vector.indexer.base import BaseIndexer
from gold.vector.text_builder.adc import ADCTextBuilder

class AdcsIndexer(BaseIndexer):
    def __init__(self, **kwargs):
        super().__init__(ADCTextBuilder(), **kwargs)
