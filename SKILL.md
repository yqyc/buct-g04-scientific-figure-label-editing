---
name: scientific-figure-label-editing
description: Edit an existing scientific figure when correct replacement labels, a confirmed Chinese-English glossary, target locations, font requirements, or a Chinese/English/bilingual output mode are supplied. Use for spelling, numbers, units, scientific symbols, long-label layout, and bilingual labels while preserving non-target graphics. Do not use to redraw charts from raw data, unify the visual style of a figure series, or invent translations that the case did not supply.
---

# 科研图文字修正与中英双语排版

## 目标与边界

把案例明确指定的标签改成给定文字，并交付真实可打开的最终图片、基于最终图片的标签核对结果及符合案例契约的 `result.json`。原图是**编辑底稿**，不是风格参考；除目标文字及其必要排版区域外，不改变科学内容、图形结构、颜色和指示关系。

只使用案例给定的正确文本或中英对照。不得自行翻译、释义、纠错、缩写或删除科学限定语；不得因用户用中文提问就把英文图稿改成中文。本题不负责从原始数据重绘图表、统一系列图风格或决定未经确认的术语翻译。

## 1. 先解析案例，不要猜固定字段

1. 读取 `/input/case.json`、运行时 `task.md` 和 `environment/resources.yaml`。列出实际输入文件，打开原图查看，而不是只根据文件名推断内容。
2. 从案例中确认：`case_id`、原图、目标标签及对应对象、准确替换文本或中英对照、目标语言及作用范围、字体/字号/画布要求，以及 `output_contract` 的全部必填字段、文件名和路径规则。
3. 在 `/app/work` 建立内部标签清单，每个目标至少记录：对应对象、原文字、最终精确文本、目标语言、允许编辑区域、字体要求和关联的箭头/曲线/节点。多行文本同时保存完整逻辑文本与拟定显示行。
4. 建立交付映射：每个契约字段对应哪个真实产物、采用什么格式、如何验证。若字段或必要输入存在冲突，记录冲突并采用案例明确给出的更高优先级要求；不要自行补造科学内容。
5. 查看实际可用的图片编辑/生成能力。选择支持原图输入的编辑工具，而不是仅凭文字提示重新生成一张无关图片。若工具支持高细节或文字优先模式，中文、密集标签、上下标和希腊字母任务使用该模式。

## 2. 固定文字和语言范围

- 给定文本逐字符使用，保留大小写、连字符、空格、数字、希腊字母、上下标、单位及科学限定语。换行可调整，逻辑文本不得增删。
- **中文模式**：目标位置使用给定中文；**英文模式**：使用给定英文；**双语模式**：两种给定文本均完整出现。案例未规定顺序时，同一标签可用中文一行、英文一行，不增加第三种语言、装饰性翻译或未要求版本。
- 语言模式的作用范围由案例决定。只改明确目标；若案例要求整图转换，也只使用已确认的对照。变量、单位、国际通用符号和给定缩写不是需要清除的“另一种语言”。
- 非目标文字保持原样，不因它看起来不规范而顺手修改。

## 3. 优先局部编辑，保护原图

按可用工具选择下列方法；本题必须实际调用图片编辑/生成能力，但最终交付可以采用更可靠的局部精确合成，而不是直接接受模型整图。

1. **先保留一次真实模型编辑候选。** 用原图和完整精确指令生成候选，用于检查模型能否直接完成、辅助定位及比较排版。不要因模型返回成功就跳过读回。
2. **纯色或平滑背景优先精确排字。** 若能用干净矩形隔离旧文字且运行时字体覆盖全部字符，使用 `scripts/render_label_patches.py` 在原图上修复局部背景并精确排字；模型候选只作布局对照，不把它的整图漂移带入交付。工具配置、主字体/回退字体及背景限制见 `references/patch-tool.md`。脚本核验的是相对解码为RGBA的输入图、声明矩形之外的像素保持；补丁内部的非目标元素仍需视觉检查。
3. **复杂背景采用“模型清底、程序排字”两阶段路线。** 局部模型只负责去除旧字并重建目标区域背景，不让它直接书写最终精确文本。将尺寸和坐标均对齐的局部清底结果合成回原图，再以该清底图为输入，用 `background: {"mode":"none"}` 仅绘制给定文字。清底候选尺寸或对象位置不一致时舍弃，不得拉伸整图掩盖错位。无论最终相对哪张清底图合成，都要另外对照最初原图核验非目标区域。
4. **只能整图返回编辑结果时，仍要提出局部编辑指令。** 要求保持原画布尺寸、比例和所有非目标元素，不美化、不重绘、不补全、不加装饰或水印。候选若造成非目标漂移，舍弃该候选，从原图重新局部修改，不在多轮整图编辑上累积误差。
5. 模型调用失败或没有可用图片编辑能力时，如实报告阻塞，不交付伪图片或虚构完成状态。没有合适字体或字形覆盖时不得宣称文字已验证。

## 4. 给图片模型的指令必须可执行

每次调用都附原图或正确的局部底图，并包含：

- 要修改的目标对象及其位置；
- 每个标签的最终精确文本和显示换行；
- 目标语言、字体和布局约束；
- 必须保留的相邻图形、箭头及非目标文字；
- 只返回修改后的实际图片，不返回建议、提示词或说明文字。

可采用以下结构；定界符和编号是指令，不属于图内文字：

```text
Edit the attached original scientific figure; do not create a new design.
Change only the specified target labels. Render every character inside
FINAL_TEXT exactly, with the stated line breaks. Do not translate, correct,
abbreviate, add punctuation, or omit any qualifier.

TARGET 1: [object and location]
FINAL_TEXT_START
[exact supplied text, with intended display line breaks]
FINAL_TEXT_END
FONT/LAYOUT: [case requirements]

Preserve the original canvas, colors, data curves, nodes, arrows, arrow targets,
all non-target labels, and all other visual content. Keep the revised label
fully readable and associated with the same object. Do not cover a curve,
node, arrow, or another label. Do not add a watermark or an unrequested
language version. Return the edited image itself.
```

多个标签应逐一列出，不能用“等等”“同上”省略。模型若返回整图，应检查它是否实际以原图为输入，而非只借用了风格。

## 5. 长标签与双语排版

在不违反案例固定布局的前提下，按以下顺序解决拥挤：

1. 利用对应对象附近的空白，调整对齐、标签框和必要的位置；保持与同一对象的关联，不移动箭头终点或改变指示关系。
2. 按语义换行。英文在空格或短语边界换行；中文按完整词组换行；数字与单位、化学式、变量及上下标不得拆开。双语优先分成两个完整文本块。
3. 空间仍不足且案例允许时，适度缩小字号并保持同级标签一致、可读。优先保持给定字体和字号；不得为塞入文字而截断、擅自缩写或删除限定语。
4. 不默认扩大画布、改变长宽比、移动非目标图形或改引线。只有案例明确允许时才能这样做。

文字不得裁切、缺字形、互相重叠、越过允许区域或遮挡关键图形。标签位置改变后，关联关系仍需一眼可辨。

## 6. 对最终候选读回，而不是相信生成成功

打开实际保存的候选图，必要时放大局部，逐项检查：

- **文字**：目标标签逐字读回；数字、大小写、单位、希腊字母、上下标和限定语正确，旧错字无残留。
- **语言**：模式和作用范围符合案例；双语两项完整；没有未要求的语言版本。
- **排版**：无裁切、重叠、溢出、缺字形和关键图形遮挡，标签与对象关联清楚。
- **保持**：非目标文字、数据曲线、结构、颜色、箭头及其指向未变。若使用遮罩合成，可比较解码后的遮罩外像素；该计算只覆盖声明矩形之外，不能替代补丁内部的视觉检查。JPEG等有损输出不得声称逐像素一致。
- **交付**：图片真实存在且可重新打开，尺寸与格式符合案例。

OCR可辅助找错，但不能单独证明上下标、希腊字母或科学符号正确，也不能替代视觉读回。只检查提示词或文件名不算检查图片。

初次生成后最多做两次有针对性的局部重试：错字只重做错误标签；拥挤只调整换行、标签框、允许的位置或字号；非目标漂移则收紧区域并从原图重新生成。字段或路径错误只修复交付文件，不重复生图。始终为最终读回和JSON修复保留时间。若重试后仍有未通过项，如实记录，不能写“全部通过”。

## 7. 按动态契约交付

1. 最终候选放入 `/app/output`，候选和调试裁图留在 `/app/work`。只输出案例要求的语言版本和文件，不把原图或未要求版本混入交付。
2. 标签核对必须描述**最终保存图片**。若 `output_contract` 已规定文件名和结构，严格遵循；只有在未规定时才写 `/app/output/label_check.json`，逐标签记录目标、给定文本、实际读回文本、状态及必要说明，并另记排版和非目标保持检查。未知项标为未验证，不把期望文本复制成“观测文本”。
3. 写 `/app/output/result.json`：精确复制 `case_id`，满足当前 `output_contract` 的全部必填字段、类型、枚举和文件引用。不要沿用其他案例的固定字段；路径按契约使用相对或绝对形式。
4. 重新解析所有JSON，重新打开交付图片，检查每个引用路径指向本次最终产物，并核对没有未要求的语言版本。只有实际完成的检查才能记为通过；未完成或失败项须明确说明。
