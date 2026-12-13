# 项目进度

更新于 2026-12-13。当前工作包括地图版本的实机验收、JX 超薄基站版兼容性反馈和摄像头取流可行性判断。

| ID | 来源与授权 | 负责与顺序 | 范围与依赖 | 状态及验收证据 | 下一步 |
| --- | --- | --- | --- | --- | --- |
| MAP-001 | Rudy，已请求并授权发布 | Rudy 验收，1 | 中文地图标签与两倍输出。需要 HA 已安装并加载 v1.1.4 | [v1.1.4 已发布](https://github.com/rudyll/narwal_r/releases/tag/v1.1.4)。本地合成地图验证了文字和轨迹位置，已回读远端标签、版本、字体和发布说明。HA 已读回安装文件版本 1.1.4，实机画面待确认 | 在已更新的 HA 中打开地图，确认房间名称清晰且轨迹和图标对齐。普通模型 |
| JX-001 | 论坛反馈，已请求分析和拟回复 | 论坛用户提供证据，2 | JX 超薄基站版的清扫状态与按房间清扫。等待正常使用时的结果 | 论坛截图显示地图和电量可读，清扫中曾显示空闲。型号显示修复已经发布 | 若状态仍异常，收集对应时段的脱敏日志。可映射厨房时验证实际只扫厨房。收到证据后用强推理模型 |
| CAM-001 | Rudy，已授权指定两台设备短时断外网并测试官方 App | Codex 与 Rudy，3 | 逍遥 002 Max（CX7），固件 v01.09.07.06，官方 App 新建视频会话 | 在线基线有实时画面。第一轮仅隔离 UniFi 时发现 IPv4 旁路，结果无效。第二轮同时隔离 UniFi、Mihomo 两个出口，规则命中两台设备，Safari 无法载入外站，Rudy 报告 App 要连接服务器。两处测试规则已删除并回读确认 | App 断外网视频会话测试已完成。视频数据链路和独立本地接口未验证 |
| PRESET-001 | Rudy，已请求本地一键清扫预设 | Codex 实现、Rudy 实机验收 | HA 脚本或仪表盘按钮，按房间、扫拖模式、水量和次数提交本地任务。前置是当前地图的 HA 区域映射 | HA Core 2026.12.2 和模拟机器人验证动作注册、正常分发、拒绝未映射区域、换楼层、房间改名及设备拒绝。协议测试覆盖四种模式与次数字段 | [v1.2.0 已正式发布](https://github.com/rudyll/narwal_r/releases/tag/v1.2.0)，已回读标签、manifest、动作定义和发布说明。等用户反馈机型、固件和实际房间结果，强推理模型 |
| CLOUD-001 | Rudy，云端优先级 1，读官方 App 的清洁任务 | Codex 与 Rudy | 用户在隔离 HA 自行登录国行云鲸账号。先核对逍遥 002 Max 定时清扫，再检查首页快捷任务 | 3 条云端定时清扫的时间、重复日期和开关与 App 一致。App 安装包中定位到首页快捷任务 HTTP 读取路径。同一个隔离 HA 会话对 `cn-app.narwaltech.com` 请求 `GET /sweeper-map-scheme-app-server/v2/map/getTaskNameList` 和 `GET /sweeper-map-scheme-app-server/v2/map/getTaskList`，使用 `device_id` 和 `product_id` 参数，两个接口均返回与 App 首页匹配的 2 条任务。详情返回 `task_name`、`map_id` 和 `sweeper_scheme_task.cleanTask.items`，覆盖房间和清洁参数。测试全程只读 | 定时读取已在候选分支 `codex/cloud-cleaning-schedules` 实现并实测。首页快捷任务云端读取已实测，HA 尚未接入。若后续授权接入，先复用现有可选云端连接，保持读取和执行独立。强推理模型 |
| CLOUD-002 | Rudy，云端优先级 2，基础控制 | Codex | 仅用户主动连接云鲸账号时启用，显示依赖云端的功能，不自动从本地回退 | [社区云端集成报告 Freo X Ultra 实测](https://github.com/nadavbau/narwal-integration)。本集成有只读云端候选，尚无云端控制 | 依赖 CLOUD-001 的账号连接与国行验证，通过后接基础状态和命令。强推理模型 |
| CLOUD-003 | Rudy，云端优先级 3，实时视频 | Codex | 用户单独开启实时观看，遵守机型和验证码要求 | CX7 已实测官方 App 断外网无法新开视频。[Homey 说明视频走云鲸云端](https://github.com/TheBlackBush/homey-apps-support/wiki/Narwal#camera-experimental) | 依赖 CLOUD-002，之后另行验证视频会话和授权。强推理模型 |
