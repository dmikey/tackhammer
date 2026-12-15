"""Install a pinned public Tackhammer snapshot without overwriting project docs."""
from huggingface_hub import snapshot_download
from pathlib import Path
snapshot_download('dmikey/tackhammer',revision='110812e9926b3a82d50dcadba7315806bda0a3b8',
                  local_dir=Path(__file__).resolve().parent,
                  allow_patterns=['model/*','model-fast/*','workbench/embedding/*','*/adapter/*'])
