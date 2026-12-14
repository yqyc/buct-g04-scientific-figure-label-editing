# 局部精确排字工具

工具：`scripts/render_label_patches.py`。它只在调用者指定的原图矩形内修复背景并排入给定文字，不识别科学内容，也不替代图片模型或最终视觉检查。

## 适用条件

- 目标位于纯白、纯色或平滑渐变背景，且能用不覆盖曲线、箭头、节点和非目标文字的矩形圈定。
- 已知原图像素坐标、最终精确文本、字体、颜色和允许的排版区域。
- 运行时有 Python 3 和 Pillow。fontTools 为可选依赖；有它时自动检查字符覆盖并选择回退字体，没有时须用 `fallback_characters` 明确指定已知需回退的字符，并加强视觉读回。
- 输出必须是 PNG 或无损 TIFF。需要 JPEG 时不要使用本工具冒充无损交付。

复杂纹理、曲线穿过文字、无法取得干净边界时，不要用背景插值涂抹；先由局部图片编辑模型仅清除旧字并重建背景，按原坐标合成后，再用 `background: {"mode":"none"}` 精确排字。原图中的箭头、文字或边框不得作为插值的“干净边界”。

## 调用

在 `/app/work/label_patches.json` 写配置，然后运行：

```sh
python /skills/weekly-skill/scripts/render_label_patches.py /app/work/label_patches.json
```

所有相对路径相对于配置文件目录解析。脚本返回非零即失败，不得声称已生成结果。正式运行时把配置文件和 `audit_json` 都放在 `/app/work`；默认审计也写在配置文件旁，不要把未要求的审计文件混入 `/app/output`。输入、输出、审计和配置文件路径不得重合，脚本会拒绝此类覆盖。

## 配置字段

- `input_image`：原图；`output_image`：新文件，禁止覆盖原图；`audit_json`：审计文件路径，可省略。
- `patches`：一个或多个互不重叠的标签补丁。
- `rect`：`[left, top, right, bottom]`，右、下边界不包含在矩形内。
- `text`：案例给定的最终精确文本；`\n` 表示显示换行，不改变逻辑内容。
- `font_path`、`font_index`：主字体及字体集合索引。根据运行时字体清单选择，不把本机字体路径硬编码到其他环境。
- `fallback_font_path`、`fallback_font_index`：可选回退字体。有 fontTools 时，主字体缺少的字符自动使用回退字体；无 fontTools 时，只回退 `fallback_characters` 中列出的字符。
- `font_size`、`min_font_size`：`min_font_size` 默认等于 `font_size`，即默认禁止缩字。只有案例允许缩小时才显式设置更低下限；脚本逐级缩小且不截断文本，达到下限仍放不下则失败。优先通过合理换行和批准区域解决空间问题，并检查实际字号是否满足可读性及案例要求。
- `line_spacing`、`padding`、`align`（left/center/right）、`valign`（top/center/bottom）：排版参数。`rotation` 可设为0、90、180或270度；90度为逆时针旋转，适用于常见纵轴标题。旋转前后的文字都必须完整限制在 `rect` 内。
- `color`：RGB或RGBA整数数组。
- `background`（必须显式指定，无默认抹除模式）：
  - `{"mode":"none"}` 不修改背景，只绘制文字；用于已经由局部模型清底并按原坐标合成的图片，不能直接用来覆盖仍在原图中的旧字；
  - `{"mode":"solid","color":[255,255,255,255]}` 用于已知纯色；
  - `{"mode":"vertical"}` 仅用干净的上、下边界插值，适合垂直渐变；
  - `{"mode":"edge"}` 使用四条干净边界进行平滑插值，若任一边界沾有旧字、边框或图形则不可用。

脚本直接支持文本中已经给出的 Unicode 上下标字符，不自行把逻辑文本 `CO2` 改写成 `CO₂`，也不提供任意富文本基线偏移、局部斜体或粗体。案例若以格式字段而非Unicode字符指定上下标，须使用支持该格式的工具；无法支持时明确标为未验证，不擅自改变给定文本。

契约若要求JPEG，可先在 `/app/work` 生成PNG，再另存为指定格式并重新打开检查；有损压缩后不得声称非目标像素逐字节或逐像素完全一致。ICC、DPI等元数据若被案例要求，也须另行核验，不能由本脚本的画布检查替代。

## 最小示例

```json
{
  "input_image": "original.png",
  "output_image": "edited.png",
  "audit_json": "edited.audit.json",
  "patches": [
    {
      "label_id": "catalyst",
      "rect": [700, 337, 875, 428],
      "background": {"mode": "vertical"},
      "text": "TiO₂",
      "font_path": "runtime-primary-font.ttf",
      "fallback_font_path": "runtime-symbol-font.ttf",
      "fallback_characters": "₂",
      "font_size": 58,
      "min_font_size": 44,
      "color": [5, 34, 80, 255],
      "align": "center",
      "valign": "center"
    }
  ]
}
```

字体文件名只是配置结构示例，执行前必须替换为运行时真实存在且覆盖字符的字体。

## 审计与验收

审计文件记录实际矩形、渲染文本、字体、字号和计算检查：输出可重新打开、画布尺寸不变、实际文字墨迹位于各自补丁内、补丁外像素不变。旋转前先以额外空白层测量真实墨迹，避免负 bearing、斜体 overhang 和 Accent 被静默裁切。`rendered_text` 是程序输入，不是OCR结果；`visual_readback_performed` 初始固定为 `false`。只有打开最终图片逐字读回后，才能在另行生成的标签核对结果中把该项判为通过。
