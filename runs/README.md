# Run manifests

One TOML file per compared agent configuration, named `<key>.toml` (ADR-0011). It pins the agent version, the model, how it was reached or served (engine, image digest, weights revision, quantization, GPU) and the sampling. A manifest holds no secrets, only the name of the variable that holds the API key.

```
python -m cutoverbench plan runs/<key>.toml --tasks <held-out build> --job <name>
```

`plan` checks the manifest, asks a self-hosted server what it is actually serving, and writes the Harbor job config and a snapshot next to the job. The export joins each job to its snapshot. A model run is published only on a held-out task, with an isolated verifier and agent egress limited to the model host (ADR-0011 §4). `scripts/check_export.py` checks that each published configuration's hash matches its file here.

Before model runs on a new machine, run `python scripts/egress_check.py` there. It must pass, or the results do not count (ADR-0015).

A self-hosted server usually has an address only containers can use. Put it on its own Docker network, name that network in `[egress] docker_network`, and pass `--probe-url http://127.0.0.1:8000/v1` so `plan` can still ask the server what it serves.
