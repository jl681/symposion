# 02.1.2 · 哲学家语料库

辩题是「一个德性完美但终身受苦的人，还可能幸福吗？」先拆成两个可查证的问题。痛苦是否必然剥夺人的选择能力？痛苦持续多久、强度如何，会怎样影响对快乐的评价？保留这些问题之间的距离，避免由角色设定提前决定胜负。

## 两份英文文本

| Profile | MIT Internet Classics Archive 版本 | 离线短摘录 | 扩展范围 |
| --- | --- | --- | --- |
| Epictetus | [The Enchiridion](https://classics.mit.edu/Epictetus/epicench.html)，Elizabeth Carter 译 | §1、§10 | §1–20 |
| Epicurus | [Principal Doctrines](https://classics.mit.edu/Epicurus/princdoc.html)，Robert Drew Hicks 译 | §3、§4 | §1–20 |

节号以链接中的版本为准。短摘录用于测试搜索和引用。尤其要注意 Epicurus §4 的摘录只含开头的分句，完整论证还区分痛苦的强度和持续时间。不能从这句话直接推导出对终身痛苦的判断。

## 离线检索

在仓库根目录激活已安装项目的虚拟环境，运行以下命令。

```sh
symposion search --directory src/symposion/data/epictetus "pain fortitude"
symposion read --directory src/symposion/data/epictetus epictetus_epicench_s10_excerpt
symposion search --directory src/symposion/data/epicurus "pleasure pain"
symposion read --directory src/symposion/data/epicurus epicurus_princdoc_s4_excerpt
```

两个目录各自构建 BM25 索引。每个 Agent 只能从绑定的 Corpus 搜索和读取。两个索引的词频统计不同，不能直接比较分数来决定哪位哲学家更有道理。

## 扩展为完整节段

```sh
symposion import-classics --download
symposion read --directory data/processed/classics/epicurus epicurus_princdoc_s4
```

[导入器](../src/symposion/knowledge/import_classics.py) 按以下顺序处理。

1. 下载或复用本地缓存。也可以把 [epicench.1b.txt](https://classics.mit.edu/Epictetus/epicench.1b.txt) 和 [princdoc.1b.txt](https://classics.mit.edu/Epicurus/princdoc.1b.txt) 放入 data/raw/classics/，去掉 --download 离线导入。
2. 核对标题、作者、译者和连续节号。第 21 节标记第 20 节的结束。合并换行并回查短摘录，防止段落错位。
3. 每节生成一个 Passage。完整节段与短摘录的 ID 分开，避免相同引用在两个实验中指向不同长度的文本。manifest.json 记录版本、原始文件 SHA-256 和节数。再次构建时使用新的 --output。
4. 用 Corpus 加载各自目录，交给对应的 PhilosopherAgent。现有 chat 命令仍使用 Mill 身份。

相同节数便于复现实验，但两部作品的节长、议题覆盖和翻译用词都不同。后续比较拓扑时，应固定各自的语料版本，并分别记录阅读量和 token 成本。

**复习练习**：比较第 4 节的短摘录与完整节段。尝试指出一句只有完整节段才能支持的判断，再检查引用 ID 是否指向相应版本。
