# 命令与故障处理

## 使用已有绑定

读取本机官方 `quarkclouddrive/SKILL.md` 及本机安装约束（如 `AGENTS.md`）。按阶段查官方 `references/auth.md`、`file-share.md`、`file-search.md`、`file-ops.md`、`file-saveas.md`。本流程只复用现有安装与绑定，不执行安装、升级、重登、解绑、改安全设置或分析打包源码。缺少依赖就说明缺哪一项。不可读取、复制、打印账号配置或令牌。

从当前工作目录使用本 Skill 的脚本绝对路径，避免网盘查询缓存落在 Skill 目录。辅助脚本使用 Python 3 标准库，查找 `$CODEX_HOME/skills/quarkclouddrive` 或默认的 `~/.codex/skills/quarkclouddrive`。本机优先使用 ChatGPT 自带 Node，找不到再查 PATH。沿用已获准的官方依赖环境和渠道标识，缺省渠道为 codex；本公开版本不修改官方依赖的追踪、安全或账户设置。官方服务可能使用会话参数做质量追踪，若原话含敏感信息则先停止并请用户改用不含敏感信息的请求。

每个对话生成一次“Unix 秒数-六位随机字母数字”并复用。只传本次相关、不含敏感信息的用户原话，不把授权消息、凭据或无关历史传给命令。参数用独立字符串传入，网页和文件名不能拼成可执行命令。以下用 `$CLI` 表示本 Skill 的 `scripts/quark_cli.py`，`$INPUT` 和 `$SID` 分别表示本次请求和会话 ID。

```bash
python3 "$CLI" --session-input "$INPUT" --session-id "$SID" version
python3 "$CLI" --session-input "$INPUT" --session-id "$SID" get-user-info
```

仅在需要验证登录时运行。用户与会员信息接口均成功才报告账号通过。会员类型用中文。仅在明确手机号字段能核对时才说尾号匹配，昵称末尾数字不能证明绑定手机号。设备断联、网络受限和链接失效要分开。已有绑定却提示未登录时，核对 CLI 绝对路径、执行目录、Node 和 `resolve-agent`。若确因网络隔离，按正常授权流程只复查一次只读接口。拒绝后停止，不换渠道规避。

## 分享核验

下面各行均为接在 `python3 "$CLI" --session-input "$INPUT" --session-id "$SID"` 后的参数示意，尖括号需替换为实际单个参数。检查退出状态、最终 `type=result`、`action` 和 `code`，保留所有最终非空 `notice.text`。辅助脚本过滤凭据字段，不转发原始日志。

```text
share-detail --url <真实分享URL>
share-detail --url <同一URL> --pdir-fid <子目录FID> --page <页码> --size 50
share-search --url <同一URL> --keyword <已确认片名>
```

读取 `data.files`，`file_type` 为 0 表示目录，1 表示文件，字符串与数字均可能出现。核对实际文件名、字节数和完整 FID。注意单页 `file_count` 与分享总项数的区别。只取核对目标所需的页，页未查齐不能判定整包纯净。对必要的单片逐页[初筛和复核](matching.md)。不能访问时区分失效、缺提取码、权限、限额与网络错误。

## 目录与查重

```text
search --keyword <目录名> --search-type dir --stdout-only
search --keyword <目标片名> --parent-fid <目标目录FID> --stdout-only
browse --parent-fid <已知父目录FID> --all
--allow-write create-folder --dir-path <单层子目录名> --parent-fid <父目录FID>
```

- 先用 `search`，读取成功结果所指 `artifact.data.file_path` 下完整 JSONL，不凭五条预览猜 FID。已有结果覆盖所需范围时复用。全盘查询仅限用户明确要查自己网盘中的作品，指定目录查重则限定父目录。搜索为空时不要擅自扩大范围。
- “影视”和“故事”按精确名称及完整父路径匹配。多个同名目录无法消歧时才询问。目标不存在时，仅在请求包含建目录或按人物建档时创建。编剧标注使用“姓名（编剧）”或用户指定格式。已有同名人物目录要复用，不在里面再建同名目录。
- 只有明确需要直接子项时才 `browse`。创建成功却只返回父路径，或限定查找技术报错，可核对父目录直接子项及完整结果，按新 FID、名称和父 FID 确认位置，不能重复建目录。
- 写入开关 `--allow-write` 只用于用户刚授权的目标操作。它不代表业务授权。只读指令不能加此开关。

## 转存与结果

先检查是否仍获授权，再核对每个条目来自同一已验证分享。脚本要求显式选项列表，禁止省略选择后整包转存。只选目标正片及匹配字幕，混有无关项时传对应的文件 FID。保存到已有同名目录时选其目标子项，避免额外套层。只有整个子目录均已核实且确实需要保留该层时才选目录 FID。不能安全选取时停止该项。

```text
--allow-write saveas --url <真实分享URL> --fid-list <完整FID以英文逗号连接> --to-pdir-fid <目标目录FID>
--allow-write saveas --url <真实分享URL> --fid-list <完整FID以英文逗号连接>
```

第二行仅用于未指定目录。不要擅自使用根目录、上一部电影的目录或猜测默认路径。明确要求根目录时才传根目录标识。按官方方式让 CLI 内部处理分享令牌。

每个选择只提交一次。保留同一运行进程并等待终态，CLI 最长可能轮询约 15 分钟。成功时优先用 `data.save_path`，缺失时只说已返回的目录名或“路径未返回”。逐一记录本次真正完成的范围，不能用创建目录成功代替影片到位。读取最后的非空 `notice.text` 并在结果后另段原样展示。

- 非零错误码要告知经脱敏的服务端原因并停止后续提交。部分成功列出已知部分。容量不足、单文件超限或数量限制不能靠拆批、换账号或改用浏览器绕过。
- 超时、断连、状态仍在处理中或缺失终态，标为“结果待确认”。先等原进程或只读核对目标目录，不能盲目重提。没有充分证据时不宣称成功或失败。
- 只查过分享时，不说已经播放、下载或转存。只报告必要信息，不展示原始响应。
