# ADR 0348 · 在 CPU 导入时按需读取固定的向量权重

## 约束

本机导读不做生成，也不需要查询重排，仍须按既有分词器确定字符位置，按原向量模型入库。在内存紧张的 Windows 电脑上，加载通用模型栈经常比读取三份短文件更慢。直接换小模型会改变向量身份、索引与分块，无法与历史数据同条件比较。

## 实现

仅在 ReaderCpu 模式允许显式启用 CompactReader。先验证清单中的每个文件，再核对两个修订与运行库锁。已有 CUDA 安装不做覆盖。相同端口上的模式不符时拒绝复用。服务仍只监听回环，只接受入库操作，保留授权、队列、容量和原有模型标识。

- 先加载两套独立的 Tokenizers 数据。分别保留词表得分和特殊词，按固定版本的 [XLM-R 分词实现](https://github.com/huggingface/transformers/blob/main/src/transformers/models/xlm_roberta/tokenization_xlm_roberta.py) 恢复预编译字符映射和空白切分。直接沿用旧序列化预处理会改变偏移。
- 用 [PyTorch 的空设备及按引用装入方法](https://docs.pytorch.org/tutorials/recipes/recipes/module_load_state_dict_tips.html) 构建官方 BertModel。由 [Safetensors](https://huggingface.co/docs/safetensors/index) 加载 CPU 权重，严格匹配全部参数，恢复两项非持久缓冲区。拒绝残留非 CPU 张量。由官方模型执行注意力和前向计算。
- 与原路径按字符长度排批后还原次序。按实际长度生成掩码，文本中真的写有填充符时仍保留它。采用模型的[带掩码平均池化](https://huggingface.co/intfloat/multilingual-e5-small)，同时保留模型模块和网关各自的归一化，以逐值验证输出。禁止截断。

## 取舍与边界

只换通用模型封装仍需完整分配权重。自写编码器层增加长期维护和数值差异风险。这里选择固定资产下的窄适配，设备、模型和运行库变化时先拒绝，重新验证后再调整。文件映射的常驻内存会随访问范围变化。短批次工作集不能当作任意长任务的内存上界。

核对旧样例、三组示例正文、特殊字符和留出的工程输入。对照每条分词偏移和每个向量元素，另测无权限、超长、查询拒绝、真实入库和重开。CI 离线测试仅覆盖接口与保护条件。恢复原配置时先等本模式任务完成，用同样参数停止，再去掉 CompactReader 启动。没有 schema、向量格式或数据迁移，原来完整模型路径仍为默认。
