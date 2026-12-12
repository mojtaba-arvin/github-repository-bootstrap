# Immutable adoption migration bases

These files are migration inputs, not consumer installation artifacts. They are pinned by SHA-256 in `bootstrap-manifest.json` and loaded only from the exact Bootstrap source commit.

| Migration | Origin repository | Origin commit | Origin path | SHA-256 |
|---|---|---|---|---|
| `legacy-agent-policy-v1` | `mojtaba-arvin/github-repository-bootstrap` | `d0618b21528c93166e3e0142d08a424a783e7e2c` | `.github/agent-policy.json` | `8223034dc051834872470114dc6c5e9a3e8d19cd1e6daa9f059d41add59b6b6b` |
| `legacy-agent-workflow-v1` | `mojtaba-arvin/github-repository-bootstrap` | `d0618b21528c93166e3e0142d08a424a783e7e2c` | `.github/workflows/agent-task.yml` | `c6948ac484684c8432382709bad376621454b1c071578ac594342e0b1877ff2c` |
| `gateway-capabilities-v1` | `mojtaba-arvin/github-agent-gateway` | `1e7789d9948655adafc62615d00926d4049377cb` | `templates/agent-capabilities.md` | `6b10f18a9c8fca638dad8a699b23197546b16c43e39de764197d63165dbe16c8` |

| `gateway-capabilities-v2` | `mojtaba-arvin/github-agent-gateway` | `bf0f9a8904b66ce827e7790f3b22be2c32b8b141` | `templates/agent-capabilities.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-capabilities-v2` | `mojtaba-arvin/github-agent-gateway` | `c62ece165bd211888192e6f3bed0569536b40568` | `templates/agent-capabilities.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-capabilities-v2` | `mojtaba-arvin/github-agent-gateway` | `9fa3901e16c99b66569ca147c78c8c567ef2677c` | `templates/agent-capabilities.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-capabilities-v2` | `mojtaba-arvin/github-agent-gateway` | `397ab4a217b91487d6952e60f715c0f719fb3758` | `templates/agent-capabilities.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |

`gateway-capabilities-v1` is retained as a historical snapshot. The `gateway-capabilities-v2` family records immutable template snapshots, including the Gateway `0.1.0-dev.30`, `0.1.0-dev.31`, and `0.1.0-dev.32` sources. The dev30 migration base is sourced from `templates/agent-capabilities.md`, never the Gateway repository-root `.github/agent-capabilities.md`; its bytes match the existing v2 template snapshot. Bootstrap selects a base only when the destination's complete Gateway locator and Skill lock agree and the exact immutable commit is registered; unknown newer refs fail closed.

Do not edit these snapshots. A changed historical source requires a new migration ID and a new immutable base file.
