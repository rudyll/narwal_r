# 云鲸扫地机器人 — Home Assistant 集成 / Narwal CN Integration

<p align="center">
  <img src="custom_components/narwal_r/brand/narwal_robotics_logo.jpeg" alt="Narwal" width="200"/>
</p>

<p align="center">
  <a href="#中文">中文</a> · <a href="#english">English</a>
</p>

---

## 中文

云鲸扫地机器人的本地协议 Home Assistant 集成——无需云端，无需账号。

### 为什么走本地协议？

云鲸官方 App 有**地区限制**：国内购买的设备在境外无法通过 App 控制，境外版设备在国内同样受限。本集成完全绕过云端，直接通过局域网与机器人内置的 WebSocket 服务器（端口 9002）通信。只要 Home Assistant 实例和机器人在同一个 Wi-Fi 网络下，不管你在哪个地区、有没有对应账号，都可以正常使用。

### 支持型号

所有支持本地 WebSocket（端口 9002）的型号均可使用。已确认或通过 APK 分析获得产品密钥的型号如下：

| 型号 | 说明 |
|------|------|
| 云鲸逍遥002 Max (CX7) | ✅ 本地 WebSocket 已确认 |
| 云鲸 JX | ✅ 社区确认 |
| Narwal Flow (AX12) | ✅ 已确认 |
| Narwal Freo Z10 Ultra (CX4) | ✅ 社区确认 |
| Narwal Freo X10 Pro (AX15) | ✅ 社区确认 |
| Narwal J5 | APK 来源，待验证 |
| Narwal J3 / J4 / J4 Lite | ☁️ 仅云端，本地 9002 不通 |
| Narwal Freo X Ultra (AX18) | ☁️ 仅云端，不支持本地 |
| 其他 AX / BX / CX / X 系列 | 产品密钥来源于 APK 分析，待验证 |

> **密钥未知的型号：** 请运行 `tools/discover_product_key.py` 并提交 GitHub Issue 贡献密钥，注明机器人型号。

### 功能

| 实体 | 说明 |
|------|------|
| **吸尘器** | 开始/暂停/停止清扫、回充、按房间清扫（已确认本地支持）|
| **电池传感器** | 实时电量 |
| **清扫面积传感器** | 本次清扫面积（m²） |
| **清扫时间传感器** | 本次清扫已用时间 |
| **固件版本传感器** | 当前固件版本号 |
| **充电状态传感器** | 充电中 / 已充满 / 未充电 |
| **停靠状态二元传感器** | 是否在基站上 |
| **摄像头** | 实时地图及机器人位置叠加 |
| **拖地湿度下拉选择** | 干拖 / 标准 / 湿拖（显示广播值，写入待验证）|
| **吸力等级下拉选择** | 静音 / 标准 / 强力 / 最强（显示广播值，写入待验证）|
| **清洁模式下拉选择** | 扫地 / 拖地 / 扫拖同步 / 先扫后拖（只读，来自广播）|
| **地毯检测开关** | 显示广播真实值，写入待验证 |
| **AI 污渍检测开关** | 状态为推测值（机器人不广播）|
| **AI 排泄物检测开关** | 状态为推测值（机器人不广播）|
| **童锁开关** | 状态为推测值（机器人不广播）|
| **寻找机器人按钮** | 让机器人发出声音报告位置 |
| **清洗拖布按钮** | 触发拖布清洗程序 |
| **烘干拖布按钮** | 触发拖布烘干程序 |
| **清空尘盒按钮** | 触发自动集尘 |

> 注：本集成仅使用本地 WebSocket（端口 9002）。清洁模式、AI 检测、童锁等功能的写入指令目前在本地协议下不生效（机器人无响应），相关实体仅展示状态供参考。

### 安装方式

#### HACS（推荐）

1. 在 HACS → **自定义存储库** → 添加 `https://github.com/rudyll/narwal_r`，类型选 **Integration**
2. 搜索 "Narwal" 并安装
3. 重启 Home Assistant

#### 手动安装

1. 将 `custom_components/narwal_r/` 复制到 HA 的 `custom_components/` 目录下
2. 重启 Home Assistant

### 配置步骤

1. **设置 → 设备与服务 → 添加集成 → 搜索 "Narwal"**
2. 输入机器人的 IP 地址（在路由器 DHCP 列表中查看，或使用 mDNS：`NARWAL_xxxxxx.local`）
3. 集成会自动识别产品型号，通常无需手动选择
4. 如自动识别失败，会显示手动型号选择页面作为备选

### 一键清扫预设（本地）

需要 Home Assistant 2026.3 或更新版本。在扫地机实体设置中，将当前地图的房间映射到 HA 区域。升级后，已有区域映射需要保存一次，因为房间现在带地图 ID，避免在不同楼层清扫同号房间。

在 **设置 → 自动化与场景 → 脚本** 新建「清洗厨房」，添加 **运行本地清扫预设** 动作。选择这台云鲸扫地机、厨房区域、扫拖模式、拖地水量和清洁次数。保存后，将脚本加到仪表盘，也可以由自动化调用。

```yaml
alias: 清洗厨房
mode: single
sequence:
  - action: narwal_r.clean_preset
    target:
      entity_id: vacuum.narwal_vacuum
    data:
      areas:
        - kitchen
      mode: mop
      water_level: normal
      passes: 2
```

将示例里的实体和区域换成你自己的。预设保存在 HA，通过局域网发送。仅扫地时水量不影响任务；先扫后拖的次数同时应用于扫地和拖地。第一次使用时，从基站开始，先确认机器人只清扫选中的房间，再启用定时自动化。

### 读取定时清扫（云端，可选）

在 **设置 → 设备与服务 → 添加集成** 中选择本集成和 **云鲸账号 · 只读**，选择账号地区，用云鲸账号和密码登录，然后选择机器人。国行可用中国大陆手机号登录。这个连接可随时从 HA 移除，原有本地设备可以继续使用。HA 只保存会话信息。服务端未发放续期令牌时，会话失效后需要重新登录。

管理员可在 **开发者工具 → 动作** 中运行 **读取云鲸云端定时清扫**，选择云端连接。结果包含官方 App 的定时清扫任务名称（如有）、开关状态、定时表达式和地图 ID。这个动作只读取列表，首页的一键快捷任务、视频巡航和实时视频属于不同功能。

### 导入 App 快捷任务（国行）

在 **开发者工具 → 动作** 运行 **导入云鲸 App 快捷任务**，选择同一台机器人的国行云端连接。HA 会保存支持的任务，并返回每条预设的 ID、清扫顺序、扫拖模式和各房间的水量、次数。导入不会启动清扫。重新导入会更新同一条预设，沿用原 ID。

使用 Home Assistant 2026.3 或更新版本时，可在 **设置 → 自动化与场景 → 脚本** 添加 **运行已导入的预设**，选择这台机器人的本地扫地机实体并填入预设 ID。导入后的预设保存在 HA，执行走局域网，用的是地图内的房间 ID。设备或地图不匹配时会停止执行。自定义划区、智能模式、混合扫拖模式或当前本地动作无法保留的设置会随导入结果列为跳过。App 后续修改需要重新导入。

### 调试工具

`tools/` 目录下提供三个脚本，用于诊断和调试，**不需要安装集成**，直接在电脑上运行即可。

#### 前置条件

```bash
pip install websockets bbpb
```

---

#### `tools/discover_product_key.py` — 发现产品密钥

适用场景：新型号首次接入、产品密钥未知时使用。脚本会被动监听机器人的 WebSocket 广播，从 topic 路径中自动提取 product_key，无需发送任何指令。

```bash
# 被动监听（推荐，不干扰机器人）
python3 tools/discover_product_key.py 192.168.1.xxx

# 如果被动监听 10 秒无结果，加 --wake 参数主动唤醒
python3 tools/discover_product_key.py 192.168.1.xxx --wake
```

输出示例：
```
✅ 发现 product_key: BYWBPqSxeC
   device_id: 27a000xxxxxx
```

发现后请提交 GitHub Issue 贡献密钥，注明机器人型号。

---

#### `tools/probe_robot.py` — 连接验证

适用场景：验证机器人是否可以正常连接，查看基础状态。

```bash
python3 tools/probe_robot.py 192.168.1.xxx
# 指定已知的 product_key（可选，不指定则自动探测）
python3 tools/probe_robot.py 192.168.1.xxx BYWBPqSxeC
```

输出示例：
```
✅ 连接成功
   product_key : BYWBPqSxeC
   device_id   : 27a000xxxxxx
   固件版本    : 1.2.3.4
   电量        : 83%
   状态        : DOCKED
```

---

#### `tools/sniff_all_topics.py` — 抓取所有 topic

适用场景：调试未确认的指令 topic（如清洁模式、地毯检测等），或为新型号贡献协议数据。运行此脚本的同时在 App 中操作机器人，脚本会实时打印收到的所有 topic 和 protobuf 字段变化。

```bash
# 实时监听，打印所有广播
python3 tools/sniff_all_topics.py 192.168.1.xxx BYWBPqSxeC

# 保存到文件（同时也会在终端显示）
python3 tools/sniff_all_topics.py 192.168.1.xxx BYWBPqSxeC --out dump.json

# 限制运行时长（秒）
python3 tools/sniff_all_topics.py 192.168.1.xxx BYWBPqSxeC --duration 60
```

使用技巧：
- 在 App 中切换清洁模式、开关地毯检测等功能，观察哪个 topic 发生变化
- 对比操作前后的字段值，即可确认该功能对应的 topic 和 payload
- 确认后请提交 PR，更新 `narwal_client/const.py` 中对应的 topic 常量

---

### 致谢

本集成基于 **[@sjmotew](https://github.com/sjmotew)** 在 [NarwalIntegration](https://github.com/sjmotew/NarwalIntegration) 项目中的逆向工程成果和参考实现。本地 WebSocket 协议、Protobuf 帧结构及指令 topic 体系均由该项目发现和整理。产品密钥的社区贡献者均在源码注释中单独注明。

---

## English

A local-protocol Home Assistant integration for Narwal robot vacuums — no cloud required.

### Why local?

The Narwal app enforces **location-based restrictions**: users outside mainland China cannot control CN-market devices, and users inside China may not be able to control international models. This integration bypasses the cloud entirely by communicating directly with the robot over your local network via Narwal's built-in WebSocket server (port 9002). As long as your Home Assistant instance and the robot are on the same Wi-Fi network, it works — regardless of your region or account.

### Supported models

All models that support local WebSocket (port 9002) are supported. The following product keys are confirmed or sourced from APK analysis:

| Model | Notes |
|-------|-------|
| 云鲸逍遥002 Max (CX7) | ✅ Confirmed local WebSocket |
| 云鲸 JX | ✅ Confirmed by community |
| Narwal Flow (AX12) | ✅ Confirmed |
| Narwal Freo Z10 Ultra (CX4) | ✅ Confirmed by community |
| Narwal Freo X10 Pro (AX15) | ✅ Confirmed by community |
| Narwal J5 | From APK, unverified |
| Narwal J3 / J4 / J4 Lite | ☁️ Cloud-only — port 9002 not open |
| Narwal Freo X Ultra (AX18) | ☁️ Cloud-only — local not supported |
| Other AX / BX / CX / X models | Product keys from APK, unverified |

> **Unknown product key?** Run `tools/discover_product_key.py` and open a GitHub issue with your model name to contribute it.

### Features

| Entity | Description |
|--------|-------------|
| **Vacuum** | Start, pause, stop, return to dock, room-by-room cleaning (confirmed local) |
| **Battery sensor** | Real-time charge level |
| **Cleaning area sensor** | Current session area (m²) |
| **Cleaning time sensor** | Current session elapsed time |
| **Firmware version sensor** | Installed firmware string |
| **Charging state sensor** | Charging / fully charged / not charging |
| **Docked binary sensor** | Whether the robot is on the dock |
| **Camera** | Live map with robot position overlay |
| **Mop humidity select** | Dry / Normal / Wet (displays broadcast value; write unverified) |
| **Suction level select** | Quiet / Standard / Strong / Max (displays broadcast value; write unverified) |
| **Cleaning mode select** | Sweep / Mop / Sweep & Mop / Sweep then Mop (read-only from broadcast) |
| **Carpet detection switch** | Displays real broadcast value; write unverified |
| **AI dirt detection switch** | Assumed state — not broadcast by robot |
| **AI defecation detection switch** | Assumed state — not broadcast by robot |
| **Child lock switch** | Assumed state — not broadcast by robot |
| **Locate button** | Make the robot announce its position |
| **Wash mop button** | Trigger mop pad wash cycle |
| **Dry mop button** | Trigger mop pad drying |
| **Empty dustbin button** | Trigger auto-empty cycle |

> Note: this integration uses the local WebSocket only (port 9002). Write commands for cleaning mode, AI detection, child lock, and similar settings do not get a response from the robot over the local protocol — these entities are display-only.

### Installation

#### HACS (recommended)

1. In HACS → **Custom repositories** → add `https://github.com/rudyll/narwal_r`, category **Integration**
2. Search for "Narwal" and install
3. Restart Home Assistant

#### Manual

1. Copy `custom_components/narwal_r/` into your HA `custom_components/` directory
2. Restart Home Assistant

### Configuration

1. **Settings → Devices & Services → Add Integration → search "Narwal"**
2. Enter the robot's IP address (check your router's DHCP table, or use mDNS: `NARWAL_xxxxxx.local`)
3. The integration auto-detects the product key — no model selection needed in most cases
4. If auto-detection fails, a manual model picker is shown as fallback

### One-tap cleaning presets (local)

On Home Assistant 2026.3 or newer, map the robot's rooms to HA areas in the vacuum entity settings. After upgrading, save any existing mappings again so the selected rooms are tied to the correct floor.

Create a script in **Settings → Automations & scenes → Scripts** and add **Run a local cleaning preset**. Select your Narwal vacuum, mapped areas, cleaning mode, water level and one to three passes. Add the saved script to your dashboard or call it from an automation. See the YAML example above. The settings apply to this job over the local network. Start the first test from the dock and confirm that the robot cleans only the selected rooms before scheduling it.

### Read scheduled cleans (optional cloud connection)

Add the integration from **Settings → Devices & services**, choose **Cloud account · read only**, select the account region, sign in with your Narwal account and password, and select a robot. Mainland China accounts can use a mainland mobile number. HA stores the session details. If Narwal does not issue a refresh token, sign in again when the session expires. You can remove the cloud entry while keeping your local robot.

An administrator can run **Read Narwal Cloud cleaning schedules** in **Developer tools → Actions** and select that cloud entry. The result lists scheduled cleaning tasks, including their names when available, enabled status, timing expressions and map IDs. This action only reads the cleaning schedule. App shortcuts and video are separate features.

### Import App quick tasks (mainland China)

Run **Import App quick tasks** in **Developer tools → Actions** and select the robot's mainland China cloud connection. HA saves supported tasks and returns their preset IDs, room order, cleaning mode, and each room's water level and passes. Importing does not start cleaning. Reimporting updates the snapshot and preserves its ID.

In Home Assistant 2026.3 or later, add **Run an imported preset** to a script under **Settings → Automations & scenes → Scripts**. Select the same robot's local vacuum entity and enter the preset ID. The saved preset runs over the local network and targets the room IDs from its original map. A device or map mismatch blocks execution. The import lists any skipped tasks, such as drawn zones, smart modes, mixed cleaning modes, and settings that the local action cannot preserve. Reimport to apply changes from the App.

### Debug tools

Three scripts in `tools/` are available for diagnostics and debugging. They run directly on your computer — **no HA installation required**.

#### Prerequisites

```bash
pip install websockets bbpb
```

---

#### `tools/discover_product_key.py` — Discover product key

Use this when your model's product key is unknown. The script passively listens to the robot's WebSocket broadcasts and extracts the product key from the topic path without sending any commands.

```bash
# Passive listen (recommended)
python3 tools/discover_product_key.py 192.168.1.xxx

# If nothing is received after 10 seconds, add --wake to actively wake the robot
python3 tools/discover_product_key.py 192.168.1.xxx --wake
```

Sample output:
```
✅ Found product_key: BYWBPqSxeC
   device_id: 27a000xxxxxx
```

Please open a GitHub issue to contribute the key with your model name.

---

#### `tools/probe_robot.py` — Connection probe

Verifies the robot can be reached and shows its current state.

```bash
python3 tools/probe_robot.py 192.168.1.xxx
# Optionally specify a known product key
python3 tools/probe_robot.py 192.168.1.xxx BYWBPqSxeC
```

Sample output:
```
✅ Connected
   product_key : BYWBPqSxeC
   device_id   : 27a000xxxxxx
   firmware    : 1.2.3.4
   battery     : 83%
   status      : DOCKED
```

---

#### `tools/sniff_all_topics.py` — Topic sniffer

Use this to capture unconfirmed command topics (cleaning mode, carpet detection, etc.) or to contribute protocol data for new models. Run it while operating the robot from the App — all received topics and protobuf field changes are printed in real time.

```bash
# Stream all broadcasts to terminal
python3 tools/sniff_all_topics.py 192.168.1.xxx BYWBPqSxeC

# Also save to file
python3 tools/sniff_all_topics.py 192.168.1.xxx BYWBPqSxeC --out dump.json

# Limit capture duration (seconds)
python3 tools/sniff_all_topics.py 192.168.1.xxx BYWBPqSxeC --duration 60
```

Tips:
- Toggle cleaning mode, carpet detection, etc. in the App while the sniffer is running
- Compare field values before and after each toggle to identify the topic and payload
- Once confirmed, open a PR updating the relevant constant in `narwal_client/const.py`

---

### Acknowledgements

This integration is based on the reverse-engineering work and reference implementation by **[@sjmotew](https://github.com/sjmotew)** at [NarwalIntegration](https://github.com/sjmotew/NarwalIntegration). The local WebSocket protocol, protobuf frame structure, and topic schema were all discovered and documented there. Additional product key contributions from community members are noted inline in the source.
