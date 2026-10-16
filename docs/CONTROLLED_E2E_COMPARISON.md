# Controlled pool20/pool60 E2E comparison

预注册候选8题，实际状态：`{"NOT_RUN": 3, "ACCEPTED": 5}`。精确相同非Pack生成请求的配对数：5/8。未运行、基线未接受或意图不可复用均保留。

候选通过已有reviewed_interpretation seam复用基线实际验证单轮意图；原问题、scope、Corpus/版本、模型、Prompt和生成参数必须相同。只变pool20→60；实际消息核验失败的配对不可作同口径质量比较。

延迟边界：候选省去一次解释调用，因此两组产品Runtime总时长不具有完整E2E可比性，不声称端到端加速。逐对分别保留实际检索和生成耗时；这是严格意图复用下的检索→真实答案比较。

逐对完整答案/状态与消息可比性见忽略目录 `controlled-pair-summary.json`。Human0，因此无正式人工质量收益；单次随机生成也不支持因果或统计胜出。候选仍default-off，未推广。

5个实际可比单轮：必要方面精确Pack覆盖合计4/14→8/14，无方面覆盖回退。PTO新增60ms但仍PARTIAL；key-discard从错误/缺失触发条件变为暂定PASS；MQTT从拒答变为实质回答但按冻结Gold仍PARTIAL（QoS>0禁止项未显式回答）；H3 0-RTT与cache-auth仍拒答。3项预注册NOT_RUN未替换。

建议KEEP_CANDIDATE / DEFAULT_OFF，理由仅为这5对的可复核证据与3项实际内容改善，继续有限验证，不构成默认启用依据。配对检索中位数1172→2273ms，生成中位数1432→2765ms（各n5）；单次串行样本，完整E2E因意图复用不可比。

所有语义结果均为暴露 Development 上的 AI_PROPOSED/PROVISIONAL；Human0、独立Test0。不得将 Accepted、精确引用或 Judge 评分当作正式质量批准。原始材料与五格式审核包仅在忽略目录保留，无发布授权。
