<!-- markdownlint-disable MD033 MD041 -->

<p align="center">
  <img alt="LOGO" src="logo.ico" width="256" height="256" />
</p>

<div align="center">

## Maa_bbb

(识宝小助手)

基于 MaaFramework 制作的崩坏三小助手。图像技术 + 模拟控制，解放双手！由 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) 强力驱动！

[点击申请加入小助手交流群](<https://qm.qq.com/q/XrFQKgGvaI>)

遇到问题请提 Issue，也欢迎在反馈时附上日志，帮作者更快定位问题。

**本助手完全免费，没有任何收费的地方。如果你是买来的请举报拉黑商家，同时可以告诉作者是谁在卖。**

</div>
<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3776AB">
  <img alt="license" src="https://img.shields.io/github/license/miaojiuqing/Maa_bbb">
  <img alt="platform" src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-blueviolet">
  <img alt="android" src="https://img.shields.io/badge/Android-APK-3DDC84?logo=android&logoColor=white">
  <img alt="commit" src="https://img.shields.io/github/commit-activity/m/miaojiuqing/Maa_bbb">
   <a href="https://mirrorchyan.com/zh/projects?rid=Maa_bbb" target="_blank"><img alt="mirrorc" src="https://img.shields.io/badge/Mirror%E9%85%B1-%239af3f6?logo=countingworkspro&logoColor=4f46e5"></a>
</p>

---

## 简介

**Maa_bbb** 是由 miaojiuqing（淼九清）开发的崩坏三游戏自动化工具，覆盖日常、周常、周期性（超弦空间 / 冒险委托）、往世乐土、商店、活动与自动战斗等场景，基于 MaaFramework 驱动。

**注意：** 本项目推荐使用 mumu 模拟器(好用)、雷电模拟器，其他模拟器没测过。PC 请设置为 16:9 分辨率。

[视频链接](<https://www.bilibili.com/video/BV1Ld42z1ERu>)

[点击链接加入群聊](<https://qm.qq.com/q/XrFQKgGvaI>)

### **别下到纯UI了 [点我下载](https://github.com/miaojiuqing/Maa_bbb/releases/)**

Release 页面同时提供 Windows（win-x86_64 / win-aarch64）、macOS、Linux 压缩包与安卓 APK，压缩包文件名形如 `Maa_bbb-win-x86_64-版本号.zip`。

如果你不知道应该下载哪个版本，Windows 用户请认准 x86_64 字样；解压后主程序为 `mab.exe`（Linux 为 `mab`，macOS 为 `MFW.app`）。

---

## PC端使用须知

### 游戏设定

游戏需在 设置 -> 辅助 中，关闭显示菜单提示

![操作图指引](<https://s21.ax1x.com/2025/10/16/pVqBJde.md.png>)

错误示例

![错误示例](<https://s21.ax1x.com/2025/10/16/pVqBYIH.md.png>)

正确示例

![正确示例](<https://s21.ax1x.com/2025/10/16/pVqBNid.md.png>)

### 命令行与工作排程器

本项目目前使用 [MFW-PyQt6](https://github.com/overflow65537/MFW-PyQt6/releases) 作为前端 GUI 与可执行入口。

命令行使用请参考 MFW-PyQt6 的说明

> MFW 开关写在分隔符 `--` 之前；之后仅传给 Qt。
>
> - `--config-id <ID>`：使用指定配置 ID 启动（可用 `--config-id=<ID>`）
> - `--direct-run`：启动后直接运行任务
> - `--force-restart`：强制启动，会关闭同目录下正在运行的其他 MFW 实例
> - `--dev`：启用调试模式（显示测试页）

在本项目中， config-id 为您所创建的配置在 Maa_bbb 目录下 config/configs 中的文件名，文件名不包含扩展名。

例 ```--config-id c_7a742d90d628484da8e3ee30869b35a6``` 会加载执行 ```config/configs/c_7a742d90d628484da8e3ee30869b35a6.json``` 。

当使用 Windows 工作排程器运行 Maa_bbb 时，不要忘记勾选“使用最高特权执行”。

动作选项卡中，无需填写“起始于”选项。

### 战斗类任务的注意事项

自动战斗（乐土版）与自动战斗pro 等所有涉及键码输入的任务，无法使用后台运行功能。

运行战斗时，请一定不要点击键盘上的特殊键(如 Win, Ctrl, Alt 等)，**⚠️否则可能会导致整个电脑界面被各种各样快捷键唤出的窗口占满导致无法操作！！！**

若一定需要暂停，请按下ESC进入暂停界面后等待两三秒，这时候再去进行其他操作(正常情况下识别到暂停界面将不会进行任何操作，若想继续战斗点击暂停界面的继续战斗即可)

## 主要功能

> 界面任务按「日常 / 周常 / 周期性 / 商店 / 活动 / 单独运行工具」分组，并内置三个预设：**日常-简化版**（每天都能做的任务）、**日常-完整版**（日常 + 周常 / 周期性任务）、**建议单独运行**（乐土、打灰、洗词缀、自动战斗、过剧情、测试）。

> 以下任务在预设中**默认不勾选**，需要时请手动勾选：往世乐土、超弦空间(深渊)、乐土每周商店购买、舰团保税仓库委托申请、每日40晶体核心、退出/关闭游戏。

### 启动

- ✅ 崩坏三 启动！
  - ✅ 手机和模拟器共用「自动启动游戏」开关, 默认开启, 每次任务最多启动一次所选渠道的游戏
  - ✅ 已手动打开游戏时可关闭自动启动, 从当前画面继续进入主界面
  - ✅ 到首页后重复等待处理弹窗，可设重复轮数与每轮等待秒数
  - ✅ 渠道服叉叉处理
  - ✅ 会自行确认/领取所有奖励；截图方式优先 PrintWindow，也可在 FramePool、GDI 之间切换
- ✅ 退出/关闭游戏（仅关闭游戏，运行结束是否关闭软件可在软件内设置）

### 日常

- ✅ 材料远征（体力不足时可选自动吃药）
- ✅ 家园
  - ✅ 金币与体力领取（活跃玩家可关闭体力领取）
  - ✅ 打工
  - ✅ 远征派遣
- ✅ 舰团
  - ✅ 每日委托
  - ✅ 每周活跃奖励
  - ✅ 保税仓库委托申请（默认不勾选，可设目标材料与阈值）
  - ✅ 模拟作战室-减负
- ✅ 奖励领取
  - ✅ 日常奖励领取-第一次（领芽衣体力）
  - ✅ 日常奖励领取-第二次（下线前领奖励）
  - ✅ 日常活跃专领
  - ✅ 凭证奖励尝试领取（可选是否氪金）
  - ✅ 领取邮箱奖励

### 周常

- ✅ 每周答题-减负（做完题后配合日常奖励领取）
- ✅ 每周分享（可设重复次数；每次运行都会点，不检查是否已分享）
- ✅ 每周吼姆秘宝
- ✅ 拓境战幕-减负
- ✅ 记忆战场-减负（出击模式只打积分怪）
- ✅ 万象虚境
  - ✅ 挑战模式可选「1-5战斗6-7减负」「减负模式」「战斗模式」，层数、副本、挑战次数、是否消耗时序通行证可设
- ✅ 往世乐土（见下方「乐土」）

### 周期性

- ✅ 超弦空间(深渊)（仅桌面端，默认不勾选）
  - ✅ 打完自动检查领取奖励、预设编队更换、自选战斗逻辑与特殊处理
  - ✅ 只打前三层、检查到苦痛及以上段位直接退
  - ⚠️ 模拟器暂未适配；非老登不建议使用
- ✅ 超弦空间new（仅安卓端 / MuMu 模拟器）
  - ✅ 上方三关与下方一关分别选择 A/B/C/D 队，识别方案名称后按角色与队伍出招表战斗
  - ✅ 只打前三层、苦痛及以上段位直接退、测试模式
  - 详细说明见 [超弦空间new使用说明](docs/超弦空间new使用说明.md)
- ✅ 冒险委托-减负（樱色轮回、后崩坏书 1、后崩坏书 2、天命总部；优先级可调，最高为水晶；PC 端后崩2 默认地图不会自动切换）

### 乐土

- ✅ 往世乐土-周常通关（桌面端 + 安卓端，默认不勾选）
  - ✅ 7 位角色 × 7 种流派：窈窕谍影（华裳）、浮生·渡尘之羽（极诣+玄迹）、时序之律者（遍历）、天命难逃（周六）、愈生佑翎（澈愿）、真我·人之律者（初见+初念）、女武神·重机（底火）
  - ✅ 战前增益选择、真我刻印自选、刻印优先级、门的选择优先级、禁用刻印（当前支持鏖灭）
  - ✅ 商店处理策略（自动购买 / 绕过，安卓端可单独配置）
  - ✅ 17 层完成后任选英桀门进入并退出结算，继续领取周常奖励
  - ✅ 有上次未完成的进度会直接结算
  - ✅ 只需勾选本任务，无需另勾「自动战斗」；版本更新后务必重新选择一遍角色流派
  - 使用说明见 [往世乐土使用说明](docs/往世乐土使用说明.md)（文档角色列表可能滞后，以界面选项为准）
- ✅ 克莱茵在线乐土打灰（单独运行工具，自己会找路）
  - ✅ 刷取模式：减负模式刷、只打一层、浅层序列
  - ✅ 无限刷取（可设重复次数，想一直刷就设一个很大的值）
  - ✅ 首层复刷（一直打第一层）
  - ✅ 出击后交棒：与「往世乐土」连跑时只走到女武神准备界面并出击，进入第一层立刻结束，由紧随其后的往世乐土接管（须排在往世乐土前面）
  - ✅ 战斗结束缓冲次数、每次前进走多久与间隔
  - ⚠️ 战斗途中停止任务会死机，属于正常现象，请等战斗结束再停止

### 商店

- ✅ 后勤终端物品购买
  - ✅ 仅购买金币、仅购买星石、购买星石和金币的所有物品（萌新别选，还挺贵的）
- ✅ 每日40晶体核心（界面选项 label 为「每日30晶体核心」，萌新别选）
- ✅ 乐土每周商店购买（默认不勾选）
  - ✅ 可购买聚能·空间透镜、相转移镜面、吼吼休假卷、时序通行证
  - ✅ 锚点阈值 70% / 75% / 80%，锚点偏好可选，色块识别乐土币不足
  - ⚠️ 不稳定，建议打完乐土再用
- ✅ 每周虚境商店1星石的90张虚境挑战卷（界面 label 为「每周购90虚境票」）
- ✅ 卖材料换星石（可自选换取材料，没加成会自己退）
- ❌ 每月商店选购
- ❌ 每版本商店选购——每个版本相隔的天数都不一样，感觉没必要做

### 活动

- 🚧 当期活动日常（太难的不做，有 PVP 元素 / 会影响其他玩家的不做）
  - 当前版本的活动任务暂未在界面开放（任务已注释，等待新活动适配）
  - 已适配过：繁星旅航每日挑战、论文危机收菜、天命特别教室、回忆玩具小屋
  - 进度活动奖励领取（甜趣沙集、晚秋拾光）同样暂未开放

### 单独运行工具

#### 自动战斗（乐土版）

- ✅ 通用战斗逻辑-开环/用人偶（默认）
- ✅ 通用战斗逻辑-禁开环/禁人偶
- ✅ 通用战斗逻辑-禁武器技
- ✅ 薇塔-开环流
- ✅ 崩落华-普攻流（PC 推荐，模拟器不推荐，A 太慢了）
- ✅ 嗨♪爱愿妖精-开环流
- ✅ 只按武器技（适用于大月下）
- ✅ 花火大招特殊处理（通用战斗逻辑下快速过掉花火大招）
- ✅ 乐土角色专用流程（测试）：窈窕谍影-华裳、时序之律者-遍历、浮生·渡尘之羽-极诣+玄迹、天命难逃-周六、愈生佑翎-澈愿、真我·人之律者-初见+初念、女武神·重机-底火
- 说明：仅在检测到战斗状态（左上角暂停）才会运行，只执行战斗、不负责寻路与找门；键位选择为推荐模式；模拟器运行会比较卡

#### 自动战斗pro

- ✅ 理之律者（理律）
- ✅ 梅比乌斯（蛇蛇）
- ✅ 自动切换角色
- 说明：新框架，针对单个女武神精细编写，目前只支持上面 2 位角色；正常使用请用「自动战斗」

#### 自动过剧情

- ✅ 纯点击跳过（看到跳过就点，会忽略“今日不再提示”，可能错过 CG）
- ✅ 无视跳过正常过剧情-自动选择选项（自动选第一个）
- ✅ 无视跳过正常过剧情-手动选择选项（遇到对话选项会停）
- ✅ 早期剧情的剧情跳过（双悬浮窗那种老的）
- 说明：处于剧情中时自动点击跳过，正常情况下不会主动结束任务

#### 圣痕洗词缀（智能版）

- ✅ 任务「洗词缀」下的「洗词缀V2」，从游戏内重构结果页启动
- ✅ 洗词缀模式：直接洗词缀（普通重构）/ 词缀锁洗词缀（定向重构）
- ✅ 单条高攻或两条之和达标、目标总攻击力、角色属性与武器类别、重构次数上限（默认 500）
- ✅ 同时读取新旧词缀并择优先写入，旧达标保留，写后校验，OCR 识别抗错
- 详细说明见 [圣痕洗词缀 V2](docs/圣痕洗词缀V2.md)

#### 其他

- ✅ 攻略图存放（空任务，用于自动识别和自动下载攻略图）
- ✅ 只是测试（作者的测试任务）

## 选择所要使用的 UI

### MFW-PyQt6（当前使用）

- 功能丰富，支持自定义任务流程、每周任务周期执行等
- 本项目 Release 已内置打包好的 MFW（CFA 版），一般无需单独下载
- 下载 [Releases](https://github.com/overflow65537/MFW-PyQt6/releases) 包
- 由 [overflow65537](https://github.com/overflow65537) 开发维护

### MFAAvalonia（已弃用，不与当前CFA冲突）

- 社区 [SweetSmellFox](https://github.com/SweetSmellFox) 编写的基于Avalonia的GUI，内置MaaFramework直接控制任务流程
- 打包自动发版，可满足大部分需求
- [项目地址](https://github.com/SweetSmellFox/MFAAvalonia/)

## 使用模拟器还是 win32

### ADB（模拟器）

- 软件启动后左上角资源选择对应渠道的安卓资源（官服 / B服 / OPPO渠道服 / 华为渠道服 / 应用宝渠道服 / VIVO服 / 九游服 / 小米服，渠道服资源仅安卓端可用），然后右边检查窗口是否为“下载了崩坏三的模拟器”，模拟器分辨率自行设置为16:9，可以挂后台！

### win32（电脑客户端）

- 软件管理员启动后左上角资源选择“桌面端”，然后右边检查窗口是否为“崩坏3”，游戏内窗口自行设置为16:9 (你开全屏分辨率是16:9就能全屏用，不能就乖乖窗口化)，触控与截屏模式默认即可，后台鼠标会闪烁属于正常现象。

### 繁中客户端（实验性）

- 资源选择「键鼠操作（繁中）」或「纯键盘操作（繁中）」，会在对应操作方式的基础上叠加 `resource_tw` 繁中兼容覆盖包
- 目前日常与商店可用，往世乐土前半段可用；刻印优先级与 17 层结算尚未完善
- 进度与已知问题见 [繁中兼容_说明与进度](assets/resource/resource_tw/tools/繁中兼容_说明与进度.md)

## 常见问题

提问前请检查

### 模拟器

- 模拟器的分辨率是否为16:9
- 任务名中带“减负”字样的任务你是否解锁减负功能

### Android（安卓）

<details>
<summary>安卓版使用教程参考</summary>

  [视频教程可参考](<https://www.bilibili.com/video/BV1reLp6GEeF?>)

  ![安卓版教程.jpg](https://image.989464244.xyz/file/BQACAgUAAyEGAATrAAHMTwADEGqqVoBHRZQjPMkxxjiIRcf4dCmCAAJ1IAAC_uNQVeJCEKEic1NVPQQ.jpg)

</details>

### PC端

- 左上角的资源选择是否为“桌面端”
- 游戏分辨率是否为16:9
- 游戏辅助菜单是否已关闭(关闭方法在上面)
- 游戏操控方式是否为键鼠或纯键盘(纯键盘需同时选择“纯键盘操作”资源)
- 软件右上角的窗口选择是否为崩坏3
- 请检查您启动时是否是以管理员方式启动（右键 mab.exe -> 使用管理员权限运行）
- 请通过截图测试查看当前截图是否正常，若非正常请自行更换截图方式
- 反馈问题请附上日志文件 `debug/maafw.log` 以及问题界面的截图
- 提示“应用程序错误”，一般是缺少运行库，请尝试安装 [vc_redist](https://aka.ms/vs/17/release/vc_redist.x64.exe)

### QA

> Q:我软件启动之后显示“资源加载失败”怎么办
>
> A1:打开安装目录，删除除了config之外的文件夹，然后下载最新版拖入安装目录，之后再次启动即可
>
> A2:作者搞错了，等更新，一般半小时之内解决

> Q:我是XXX渠道服的，我在软件资源列表未寻找到我的渠道服的资源
>
> A:包名给我，手机抓取包名方法为：启动你要抓取包名的崩坏3后，切换后台，设置-应用-找到你刚刚启动的要抓取包名的崩坏3，点进去会显示包名，复制给我就好。如果是模拟器的话，直接进群发送APK文件给我我来抓

> Q:我任务奖励领取功能一直不点是为啥
>
> A:你黑边没关，滑到最上面看一下如何关闭

> Q:怎么导出日志
>
> A:软件内点击可以导出日志，若该bug可以稳定复现的话最好导出前删除debug文件夹之后再触发一次bug之后再导出

> Q:我运行了安装目录中的依赖库安装后，软件与cli均双击无法启动，但shift+右键命令行输入./mab.exe可以启动是为什么
>
> A:邪恶的微软犯病了，请右键 mab.exe -> 属性 -> 解除锁定 后再次尝试

> Q:往世乐土应该怎么勾选任务
>
> A:只需勾选「往世乐土」一个任务，不要同时勾选「自动战斗」。版本更新后请重新选择一遍角色流派；有上次未完成的进度会直接结算；17 层完成后需任选英桀门进入并退出才会结算。

## 关于新版mumu模拟器如何连接

MuMu 模拟器 5.0 起修改了 adb 路径、模拟器程序名及安装路径。在更新了 MuMu 5.0 后：

若使用 MuMu 的默认 adb，须重新检测或手动修改 MAA 中的「设置 - 连接设置 - ADB 路径」：

- 原路径：`{安装目录}\shell\adb.exe`
- 新路径：`{安装目录}\nx_main\adb.exe`

若开启自动启动模拟器，须重新设置「设置 - 启动设置 - 模拟器路径」：

- 原路径：`{安装目录}\shell\MuMuPlayer.exe`
- 新路径：`{安装目录}\nx_device\12.0\shell\MuMuNxDevice.exe`

## 免责声明

本软件开源、免费，仅供学习交流使用。若您遇到商家使用本软件进行代练并收费，可能是分发、设备或时间等费用，产生的费用、问题及后果与本项目无关。

在使用过程中，Maa_bbb 可能存在任何意想不到的 Bug，因 Maa_bbb 自身漏洞、文本理解有歧义、异常操作导致的账号问题等开发组不承担任何责任，请在确保在阅读完用户手册、自行尝试运行效果后谨慎使用！

只能说同类型项目没有被封案例，但是谁也无法保证百分之百不会被判定为外挂

游玩带有辅助检测的竞技类游戏（如CSGO，瓦罗兰特等）时，请尽量不要同时使用本助手

## 常用工具

1. 调试：[MaaDebugger](https://github.com/MaaXYZ/MaaDebugger) 进行调试json节点.
2. 截图、取色、取区域: [MFATools](https://github.com/SweetSmellFox/MFATools)
3. 战斗逻辑开发：[开发文档](https://github.com/miaojiuqing/Maa_bbb/blob/main/docs/zh_cn/%E6%88%98%E6%96%97%E9%80%BB%E8%BE%91%E7%BC%96%E5%86%99%E6%8C%87%E5%8D%97.md)

## 相关项目

1. [MaaFramework](https://github.com/MaaXYZ/MaaFramework)伟大无需多言，没有MaaFramework就没有MAA_bbb
2. [M9A](https://github.com/MAA1999/M9A)借鉴学习了不少思路，不愧是最佳实践.jpg
3. [HonkaiHelper](https://github.com/Aues6uen11Z/HonkaiHelper)我觉得这个项目很棒，学习了前置准备和一些日常任务完成方式
4. [MAA_Punish](https://github.com/overflow65537/MAA_Punish)同款自动战斗，原汁原味（因为是E佬写的战斗框架所以包原汁原味的）
5. ~~[MFAAvalonia](https://github.com/SweetSmellFox/MFAAvalonia/) — 社区 SweetSmellFox 编写的基于Avalonia的GUI，内置MaaFramework直接控制任务流程~~
6. [MFW-PyQt6](https://github.com/overflow65537/MFW-PyQt6) — 社区 overflow65537 编写的PyQt6 GUI，功能丰富，支持自定义任务流程
7. [AUTO-MAS](https://github.com/AUTO-MAS-Project/AUTO-MAS) — 多脚本统一管理平台，始于MAA但不止MAA，支持集中管理多个游戏自动化脚本

## 鸣谢

本项目由 **[MaaFramework](https://github.com/MaaXYZ/MaaFramework)** 强力驱动！

感谢以下开发者对本项目作出的贡献(还有开发群里的各位都很感谢):

<a href="https://github.com/miaojiuqing/MAA_bbb/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=miaojiuqing/MAA_bbb&max=1000" alt="Contributors to MAA_bbb"/>
</a>

## Star数量历史趋势

<a href="https://github.com/miaojiuqing/MAA_bbb/stargazers">
  <img alt="miaojiuqing/MAA_bbb Star History" src="https://raw.githubusercontent.com/miaojiuqing/MAA_bbb/star-history/star-history.svg" width="700" />
</a>

> 📈 这张图由仓库里的 [Star History](https://github.com/miaojiuqing/MAA_bbb/blob/main/.github/workflows/star-history.yml) 工作流每天用 GitHub 官方接口自动生成，数据和图片保存在 [`star-history`](https://github.com/miaojiuqing/MAA_bbb/tree/star-history) 分支，不依赖第三方在线图表服务
