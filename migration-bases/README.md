# Immutable adoption migration bases

These files are migration inputs, not consumer installation artifacts. They are pinned by SHA-256 in `bootstrap-manifest.json` and loaded only from the exact Bootstrap source commit.

| Migration | Origin repository | Origin commit | Origin path | SHA-256 |
|---|---|---|---|---|
| `legacy-agent-policy-v1` | `mojtaba-arvin/github-repository-bootstrap` | `d0618b21528c93166e3e0142d08a424a783e7e2c` | `.github/agent-policy.json` | `8223034dc051834872470114dc6c5e9a3e8d19cd1e6daa9f059d41add59b6b6b` |
| `legacy-agent-workflow-v1` | `mojtaba-arvin/github-repository-bootstrap` | `d0618b21528c93166e3e0142d08a424a783e7e2c` | `.github/workflows/agent-task.yml` | `c6948ac484684c8432382709bad376621454b1c071578ac594342e0b1877ff2c` |
| `gateway-capabilities-v1` | `mojtaba-arvin/github-agent-gateway` | `1e7789d9948655adafc62615d00926d4049377cb` | `templates/agent-capabilities.md` | `6b10f18a9c8fca638dad8a699b23197546b16c43e39de764197d63165dbe16c8` |

Do not edit these snapshots. A changed historical source requires a new migration ID and a new immutable base file.
