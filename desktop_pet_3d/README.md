# Carlton 3D 桌宠 (Electron + three.js)

**实时 3D** 渲染的桌面宠物：直接加载 `carlton.glb`，播放其内嵌动画 `Carlton_InGame_Waltz_Spin`，透明背景、无边框、始终置顶、可拖动。

## 为什么用这个架构

之前的 2D 精灵方案分辨率低（把 3D 渲成序列图）。本方案用 **Electron + three.js 实时渲染**（与开源项目 xiaokeai 小可爱同款技术栈），
任意分辨率都清晰，并且能直接播放 glb 内嵌的骨骼动画，而不是预渲染的图片。

## 运行（开发）

```bat
npm install
npm start
```

## 打包（便携单文件 exe）

```bat
npx electron-builder --win portable
```

产物在 `dist/CarltonPet3D.exe`（单文件，双击即用）。

## 操作

- **左键拖动**：移动宠物
- **鼠标滚轮**：缩放（先点一下宠物让它获得焦点，再滚轮缩放）
- **双击**：切换 **0.25× 慢放**（「子弹时间」）
- **右键**：退出（确认框）
- **右上角 ×**：关闭
- 始终置顶、背景透明

> 双击慢放是**切换**：再双击一次恢复 1.0× 正常速度。

## 结构

| 文件 | 作用 |
|---|---|
| `main.js` | Electron 主进程：透明/无边框/置顶窗口、拖动、退出 |
| `preload.js` | 安全的 IPC 桥（拖动/退出） |
| `index.html` / `renderer.js` | three.js 场景：加载 glb + AnimationMixer 播放动画 + 灯光 |
| `lib/` | three.js r128 + GLTFLoader |
| `assets/carlton.glb` | 你的模型 |

## 换模型 / 换动画

1. 把新 glb 放进 `assets/`。
2. 改 `renderer.js` 里的 `loader.load('assets/xxx.glb', ...)`。
3. 动画默认取第一个 clip（`gltf.animations[0]`）。

## 已知事项

- Electron 运行时约 250 MB，打包后便携 exe 约 100 MB —— 这是实时渲染的代价；比 2D 精灵大，但画质原生清晰。
- 首次运行若被 Windows SmartScreen 拦截，点「更多信息 → 仍要运行」（未签名的开源包常见）。
