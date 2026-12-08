# Anthronomics simulator source
Code and fixtures for [anthronomics.garden](https://anthronomics.garden/). The main research site is [anthronomics.site](https://anthronomics.site/), with code in [OmnisVox/Anthronomics](https://github.com/OmnisVox/Anthronomics).

Start with [Reproduce it or prove it wrong](reproduce/README.md). Run the recorded UI with `python3 -m http.server 8000 --directory dist`. Running the Python engine and reviewer challenge requires Python 3.12, without additional Python packages:

```sh
python3 reproduce/reproduce.py . --out observed.csv
```

The original EconoSim V8.10 engine is under `engine/EconSimV8_10_Package/`. The v0.3.0 release candidate includes a local staging runner; it is not approved for production deployment. Recorded results use synthetic assumptions and do not validate a real economy.
