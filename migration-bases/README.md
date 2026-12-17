# Immutable adoption migration bases

These files are migration inputs, not consumer installation artifacts. Each historical Gateway commit is registered in `GATEWAY_CAPABILITY_BASES` with its exact `VERSION`, immutable `templates/agent-capabilities.md` origin, snapshot path, and SHA-256. The loader verifies every registered snapshot from the exact Bootstrap source commit; regression tests independently verify every registry digest.

The source is always the Gateway installation template named by that commit's `templates/target-installation-manifest.json`. Do not substitute the Gateway repository-root `.github/agent-capabilities.md`: it is not the consumer installation source.

| Child migration | Gateway commit | Gateway VERSION | Exact origin path | Bootstrap snapshot | SHA-256 |
|---|---|---|---|---|---|
| `gateway-child-capabilities-v1` | `1e7789d9948655adafc62615d00926d4049377cb` | `0.1.0-dev.7` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-v1.md` | `6b10f18a9c8fca638dad8a699b23197546b16c43e39de764197d63165dbe16c8` |
| `gateway-child-capabilities-v1` | `bf0f9a8904b66ce827e7790f3b22be2c32b8b141` | `0.1.0-dev.9` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-v2.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-child-capabilities-v1` | `615e6e0984dedf5e53482ea3496f52fda0089c64` | `0.1.0-dev.10` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-v2.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-child-capabilities-v1` | `e9920a81af2ca57e0843c494c9241bceb9ee852c` | `0.1.0-dev.14` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-v2.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-child-capabilities-v1` | `29586ae1812de18759eea13b35877711d67be4bb` | `0.1.0-dev.16` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-v2.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-child-capabilities-v1` | `4e860a14efc0376661e05930d1394481d61162fd` | `0.1.0-dev.19` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-v2.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-child-capabilities-v1` | `f0a74d0aa000696c2f3c0ccd228e5e228f104890` | `0.1.0-dev.1` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-legacy-f0a74.md` | `ce7c30dd0023fc444ac8b6a35cd45e40e99a2beef69185896e6bbb9e4b48708f` |
| `gateway-child-capabilities-v1` | `9fa3901e16c99b66569ca147c78c8c567ef2677c` | `0.1.0-dev.31` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-v2.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-child-capabilities-v1` | `397ab4a217b91487d6952e60f715c0f719fb3758` | `0.1.0-dev.32` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-v2.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-child-capabilities-v1` | `c62ece165bd211888192e6f3bed0569536b40568` | `0.1.0-dev.30` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-dev30.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-child-capabilities-v1` | `f0449ac02c74de7bf2c195b63e70a8198f842d97` | `0.1.0-rc.2` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-rc2-f0449.md` | `94fdcb957799b917911da096ce4377773db07f426b31077232d00f6a444ca422` |
| `gateway-child-capabilities-v1` | `02f80f6c40089e7689b4e470c49b1b3289a13084` | `0.1.0-dev.24` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-v2.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-child-capabilities-v1` | `6ec2cf505cae86b296542a37fabaeaeb2d3ca254` | `0.1.0-dev.16` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-v2.md` | `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e` |
| `gateway-child-capabilities-v1` | `c12ccf84905e40ab645cc883d153374b1e21260f` | `0.1.0-rc.2` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-current-source.md` | `28c7813dc0c2f3534ad09011655a5b11edd83696ab24dee0e84bf5f7ee8513ea` |
| `gateway-child-capabilities-v1` | `55ec64eb37f031fd6a5fc92a323f0931fbf69e80` | `0.1.0-rc.5` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-rc5-55ec64.md` | `b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58` |
| `gateway-child-capabilities-v1` | `72b81a9ec8310aa73dbd326dd56f411b64bac384` | `0.1.0-rc.5` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-current-source.md` | `28c7813dc0c2f3534ad09011655a5b11edd83696ab24dee0e84bf5f7ee8513ea` |
| `gateway-child-capabilities-v1` | `aa4152fa0b4193078e78c1803b32bb343f19f3f8` | `0.1.0-rc.7` | `templates/agent-capabilities.md` | `migration-bases/gateway-capabilities-rc5-55ec64.md` | `b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58` |

The pinned current Gateway child source is `aa4152fa0b4193078e78c1803b32bb343f19f3f8` (`0.1.0-rc.7`). Its child result must return the exact capability template SHA-256 `b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58`; any different document fails closed before reconciliation. The RC7 template is byte-identical to the `55ec64` RC5 snapshot and reuses that immutable content. The target's older `72b81a9ec8310aa73dbd326dd56f411b64bac384` RC5 lock is a distinct capability document with SHA-256 `28c7813dc0c2f3534ad09011655a5b11edd83696ab24dee0e84bf5f7ee8513ea`, registered separately from the `c12cc` RC2 alias that shares those exact bytes.

The historical source bytes were inspected at each exact commit, together with the `VERSION` file and target-installation manifest. The registry maps both commit identity and version to a verified snapshot. Matching version text or partial routing text is never sufficient.

The Bootstrap manifest's own `gateway-capabilities-v1` and `gateway-capabilities-v2` reconciliation IDs remain separate and unchanged. These child migration IDs are used only for the verified three-file Gateway child plan.

Do not edit these snapshots. If a historical source changes, add a new immutable snapshot and registry entry. Reuse a migration ID only when the reconciliation algorithm is unchanged; never point an existing commit to different bytes.
