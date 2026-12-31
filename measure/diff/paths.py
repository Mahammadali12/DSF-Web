"""Keep a new Stage 4c run separate from prior object files and failure evidence."""
import os
from pathlib import Path

build=os.getenv('DSF_FULL_BUILD')
if build and not build.replace('-','').replace('_','').isalnum():
    raise ValueError('DSF_FULL_BUILD must be a single build name')
full=Path('.bench/4b')/(build or 'sites')
work=Path('.bench')/('d-'+build if build else 'd')
