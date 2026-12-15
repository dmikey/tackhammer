"""Install a pinned public Tackhammer snapshot without overwriting project docs."""
from huggingface_hub import snapshot_download
from pathlib import Path
snapshot_download('dmikey/tackhammer',revision='11ac4b0e7aea3a28c8abb4b3c7857342ff231c15',
                  local_dir=Path(__file__).resolve().parent,
                  allow_patterns=['model/*','model-fast/*','workbench/embedding/*','*/adapter/*'])
