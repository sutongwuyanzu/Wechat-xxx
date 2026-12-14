# GroupBrief V2

从 Windows 微信的本地数据库读取指定群聊，统计消息和发言排行，生成本地统计图片；可选使用 OpenAI Images API 生成漫画。不会自动发送到微信群。

## 安装和运行

需要 Windows、已登录的微信和 64 位 Python。该读取方案在微信 Windows 4.1.15.56 的本机环境中测试过，不保证其他版本可用。

在 PowerShell 进入项目目录后执行：

```powershell
python -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
Copy-Item config.example.json config.json
```

编辑 `config.json`，将 `group_name` 改为微信中完整的群名。然后执行：

```powershell
& '.\run.ps1' -Date '2026-10-27'
```

不指定日期时统计北京时间昨天。输出位于 `reports/日期/数据指纹/`，包含统计 JSON 和图片。程序仅读取本机已同步记录，无法保证手机或其他设备上的消息已经同步到电脑。

## Codex Skill

仓库包含 [微信群记录读取技能](skills/wechat-group-reader/SKILL.md)，可按群聊、日期和成员整理本机已同步的记录。使用时如未指定群名或时间范围，助手会先询问。技能依赖本仓库及已配置的微信本地读取环境，不是独立安装包。

在仓库根目录执行以下 PowerShell 命令，创建指向仓库的技能入口：

```powershell
$skillRoot = Join-Path $env:USERPROFILE '.codex\skills'
New-Item -ItemType Directory -Force -Path $skillRoot | Out-Null
New-Item -ItemType Junction -Path (Join-Path $skillRoot 'wechat-group-reader') -Target (Join-Path (Get-Location).Path 'skills\wechat-group-reader')
```

如果入口已存在，请先检查后再处理。保留仓库目录，重新启动 Codex 后可使用 `$wechat-group-reader`。

导出的 JSON 含聊天内容，应放在被忽略的 `reports/` 目录，切勿提交或上传。图片和附件内容默认不识别。

## AI 漫画

可配置用户环境变量 `OPENAI_API_KEY`，之后在新的 PowerShell 中运行：

```powershell
& '.\run.ps1' -Date '2026-10-27' -Comic
```

该选项调用 OpenAI Images API 的 `gpt-image-2`，需要可用的 API 账户和额度，可能产生费用。当天的文本会发送给 OpenAI；发言人使用代称，但正文仍可能包含个人信息。漫画的统计页脚由本地程序绘制。请核对 AI 生成的文字；图片、语音、表情和卡片内容不参与文本摘要。

Codex 对话中的内置图片工具可以手动制作漫画；当前脚本不会自动调用该工具。默认运行只生成本地统计图。

## 统计口径与隐私

- 统计北京时间自然日；非系统消息计入消息总数和发言排行。
- 若有非系统消息的发送者无法识别、消息重复或读取过程报错，程序停止生成排行榜，避免把不完整的结果当作准确结果。
- `config.json`、`.cache/`、`reports/` 和 `.venv/` 默认被 Git 忽略。`.cache/` 可能包含数据库密钥和解密后的聊天数据，必须妥善保管。
- 本项目使用第三方读取库，微信版本、数据结构或账号环境变化可能导致读取失败。使用前应取得处理群聊内容的适当授权。

## 测试

```powershell
& '.\.venv\Scripts\python.exe' -m unittest discover -s tests -v
```

测试覆盖统计边界和模拟图片接口；模拟测试不代表真实 API 请求已验证。
