"""Install a pinned public Tackhammer snapshot without overwriting project docs."""
from huggingface_hub import snapshot_download
from pathlib import Path
snapshot_download('dmikey/tackhammer',revision='f0d495d35fbb5b66f05a3e00d86c812246e0287a',
                  local_dir=Path(__file__).resolve().parent,
                  allow_patterns=['model/*','model-fast/*','workbench/embedding/*','*/adapter/*'])
