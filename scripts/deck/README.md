# Pitch deck generator

Rebuilds `docs/Karigar_Ledger_Pitch.pptx` (needs Pillow, numpy and python-pptx; icons use the Windows Segoe Fluent Icons font).

```powershell
python scripts\deck\assets.py build\deck_assets .
python scripts\deck\build_deck.py build\deck_assets docs\Karigar_Ledger_Pitch.pptx
```
