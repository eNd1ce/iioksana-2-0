from __future__ import annotations
import os
from typing import List
class Encoder:
    def encode_query(self, q: str) -> List[float]: ...
    def encode_passages(self, texts: List[str]) -> List[List[float]]: ...
# см. полноценную версию, которую мы уже ставили ранее
