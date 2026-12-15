"""Install a pinned public Tackhammer snapshot without overwriting project docs."""
from huggingface_hub import snapshot_download
from pathlib import Path
snapshot_download('dmikey/tackhammer',revision='84f84ad23c67b1b80891d2d35ee9c318c421719b',
                  local_dir=Path(__file__).resolve().parent,
                  allow_patterns=['model/*','model-fast/*','workbench/embedding/*','*/adapter/*'])
