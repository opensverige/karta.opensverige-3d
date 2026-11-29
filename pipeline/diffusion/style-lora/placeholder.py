"""Platshållare för style LoRA till Yadong-omritningen.

Ingen vikt laddas och inget laddas ner. Lägg en lokal fil i
``style-lora/weights/`` (``.safetensors`` eller ``.pt``) när den finns.
Trigger-ord läggs inte till. Prompten styrs av multidiffusion.py.
"""

from __future__ import annotations

from pathlib import Path


class StyleLoraPlaceholder:
    """Hittar en lokal LoRA om den redan ligger på disk. Rör inte nätet."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path(__file__).resolve().parent
        self.weight_path = self._find_local_weight()

    def _find_local_weight(self) -> Path | None:
        folder = self.root / "weights"
        if not folder.is_dir():
            return None
        found = sorted(folder.glob("*.safetensors")) + sorted(folder.glob("*.pt"))
        return found[0] if found else None

    def apply(self, pipeline: object | None) -> dict[str, object]:
        """Kopplar inte in en pipeline. Dummy-körningen ska kunna gå utan torch."""
        if self.weight_path is None:
            return {
                "status": "passthrough",
                "loaded": False,
                "weight_path": None,
                "pipeline": pipeline is not None,
            }
        return {
            "status": "lokal-vikt-hittad-men-inte-laddad",
            "loaded": False,
            "weight_path": str(self.weight_path),
            "pipeline": pipeline is not None,
        }
