"""Original Chinese technical questions and AI draft Gold, never model answers.

Page numbers are physical PDF pages. All spans are rebound to verified extracted
bytes by the builder; no guessed section text or product runtime IDs are stored.
Third-party attribution and the OASIS permission notice accompany this commentary
in docs/PRIMARY_DOMAIN_THIRD_PARTY_NOTICES.md and complete exported source texts.
"""


def candidate(
    topic,
    question,
    evidence,
    aspects,
    reason,
    *,
    kind="SEMANTIC",
    history=(),
    answerability="ANSWERABLE",
    boundary="仅回答规范范围；不推断未给出的部署状态。",
    forbidden="不得改变条件、主体、版本或规范强度。",
    dependency="SINGLE_DOCUMENT_CONDITION_APPLICATION",
):
    return dict(
        topic=topic,
        question=question,
        evidence=evidence,
        aspects=aspects,
        reason=reason,
        kind=kind,
        history=history,
        answerability=answerability,
        boundary=boundary,
        forbidden=forbidden,
        dependency=dependency,
    )


CANDIDATES = [
    candidate(
        "tcp-version-source-identity",
        "固定审阅RFC9114(2022)的CONNECT段与RFC9293(2022)首页：前者引用RFC793，后者声明取代RFC793。审核报告能否悄悄把前者原文引用改成9293，或据前者仍引用793就声称9293没有取代关系？请给出可核查版本关系。",
        [("rfc9114", 17), ("rfc9293", 1)],
        [
            ("old-reference", "固定RFC9114的CONNECT段实际引用RFC0793；引用身份须按固定原文保留。", [0]),
            (
                "supersession",
                "RFC9293首页明确Obsoletes RFC793并汇集其后续更新；不能因另一固定文档保留旧引用就否认该取代关系。",
                [1],
            ),
            (
                "boundary",
                "对照报告应分别说明固定引用与后续替代规范，不得静默改原文，也不能仅凭该关系推断所有历史实现符合9293。",
                [0, 1],
            ),
        ],
        "属于固定版本和来源关系对照，不因出现两个文档就自动算复杂联合推理。",
        dependency="VERSIONED_SOURCE_COMPARISON",
    ),
    candidate(
        "h3-goaway-retry",
        "HTTP/3 服务端发来 GOAWAY(stream ID=12)，我已发出的 POST 分别在流8和12上，均无响应。两条请求都能直接自动重试吗？结合 HTTP 语义说明界限。",
        [("rfc9114", 20), ("rfc9110", 73)],
        [
            ("id12", "流12位于GOAWAY阈值及以上，属于不会处理的请求，可在另一HTTP连接安全重试。", [0]),
            ("id8", "流8低于阈值，可能已经处理；不能由未收到响应推定未执行。", [0]),
            (
                "post",
                "对流8的非幂等POST，客户端SHOULD NOT自动重试，除非有独立手段确认实际语义幂等或原请求未应用。",
                [0, 1],
            ),
        ],
        "先按流阈值区分未处理与不确定，再应用非幂等重试政策；两个文档共同决定不同POST的处理。",
        boundary="原请求业务执行状态未给出；不能替流8补写成功或失败。",
        dependency="CROSS_DOCUMENT_RULE_APPLICATION",
    ),
    candidate(
        "h3-early-response",
        "HTTP/3 服务端已返回完整响应，但用H3_NO_ERROR要求客户端停止上传剩余请求体。客户端必须因此丢弃响应吗？若响应还不完整就被取消，结论是否相同？",
        [("rfc9114", 12)],
        [
            (
                "complete",
                "不能仅因请求上传被提前终止而丢弃完整响应；客户端MUST NOT据此丢弃，因其他原因自行丢弃另论。",
                [0],
            ),
            ("partial", "取消时仅有部分响应，SHOULD NOT使用；完整与不完整响应必须分开。", [0]),
        ],
        "同页不同阶段行为存在相反约束，不能把上传终止等同于响应无效。",
    ),
    candidate(
        "h3-content-length-exception",
        "检查HTTP/3中Content-Length与DATA长度是否一致时，HEAD响应的Content-Length为1000但没有DATA，能仅凭不一致判成H3_MESSAGE_ERROR吗？一般有内容的响应不一致又应如何处理？",
        [("rfc9114", 13), ("rfc9110", 75)],
        [
            (
                "head",
                "不能仅凭HEAD响应的非零Content-Length和无DATA判错；定义为无内容的响应可声明非零长度。",
                [0, 1],
            ),
            (
                "normal",
                "定义为有内容的请求或响应，Content-Length与收到DATA长度总和不等则是malformed；检测到须作为H3_MESSAGE_ERROR流错误。",
                [0],
            ),
            ("intermediary", "处理HTTP消息的中间方（非纯隧道）MUST NOT转发畸形消息。", [0]),
        ],
        "HTTP/3的长度规则依赖HTTP方法的内容语义；HEAD例外不能删掉。",
        dependency="CROSS_DOCUMENT_EXCEPTION_APPLICATION",
    ),
    candidate(
        "h3-control-stream",
        "某HTTP/3对端把DATA作为控制流第一帧，随后又开第二条控制流，最终关闭原控制流。请逐项判断错误范围与错误码，并区分规范要求和流控建议。",
        [("rfc9114", 24)],
        [
            ("first", "控制流首帧必须是SETTINGS，否则是连接错误H3_MISSING_SETTINGS。", [0]),
            ("second", "每端只允许一条控制流，收到第二条是连接错误H3_STREAM_CREATION_ERROR。", [0]),
            ("close", "不得关闭或要求关闭控制流；关闭是连接错误H3_CLOSED_CRITICAL_STREAM。", [0]),
            ("credit", "给足控制流流控额度是SHOULD，不得把建议与上述MUST等同。", [0]),
        ],
        "同一连接三个独立违约阶段，须区分连接错误、流错误以及建议强度。",
    ),
    candidate(
        "h3-connect-half-close",
        "请检索HTTP/3 CONNECT及TCP正式规范，说明隧道建成后能否继续发HEADERS、TCP FIN与RST分别如何映射，以及TCP分段是否必须与HTTP DATA一一对应。只做只读研究。",
        [("rfc9114", 17), ("rfc9293", 30)],
        [
            (
                "frames",
                "CONNECT成功后仅允许DATA，扩展明许的扩展帧除外；收到其他已知帧应报H3_FRAME_UNEXPECTED连接错误。",
                [0],
            ),
            (
                "fin",
                "客户端结束请求方向会映射为代理对TCP发送FIN；代理收到TCP FIN会关闭向客户端发送的流方向，TCP本身允许半关闭。",
                [0, 1],
            ),
            (
                "rst",
                "TCP连接错误含RST映射为H3_CONNECT_ERROR流错误；检测到流或QUIC连接错误须关闭TCP连接。",
                [0],
            ),
            ("mapping", "TCP分段大小和数量不保证与HTTP DATA或QUIC STREAM帧一一对应。", [0]),
        ],
        "代理映射与TCP半关闭语义共同决定实现边界；检索/阶段/最终答案分别评价。",
        kind="AGENT",
        dependency="CROSS_DOCUMENT_RULE_APPLICATION",
    ),
    candidate(
        "h3-push-credit-safety",
        "客户端从未发MAX_PUSH_ID，服务端想主动推送带请求体的POST。若先获得足够QUIC单向流额度，这个push就合规了吗？分别检查两种许可。",
        [("rfc9114", 18), ("rfc9114", 32), ("rfc9110", 73)],
        [
            ("credit", "不合规：未收到MAX_PUSH_ID不能push，QUIC流额度不等于HTTP push ID许可。", [0, 1]),
            ("eligible", "可推送请求必须可缓存、安全且无请求内容或trailer；带请求体POST不满足。", [0, 2]),
            ("error", "未发MAX_PUSH_ID却收到push stream时，客户端须报H3_ID_ERROR连接错误。", [0]),
        ],
        "传输许可与应用层许可是AND关系，还须应用HTTP安全方法定义；不是并排抄两份事实。",
        dependency="CROSS_DOCUMENT_RULE_APPLICATION",
    ),
    candidate(
        "h3-0rtt-settings",
        "HTTP/3客户端按上次非默认SETTINGS发送0-RTT，服务端接受早期数据后发来更低且不兼容的限额。客户端该适用默认值、旧值还是新值？能否因TLS允许0-RTT就忽略HTTP设置冲突？",
        [("rfc9114", 30), ("rfc9114", 31), ("rfc9001", 16)],
        [
            ("stored", "尝试0-RTT时须遵守存储的设置，无存储才用默认值；收到新设置后须遵守新值。", [0]),
            (
                "incompatible",
                "服务端接受0-RTT后不得提供会被已发早期数据违反的降低限额/改变；不兼容设置须报H3_SETTINGS_ERROR连接错误。",
                [0, 1],
            ),
            (
                "layers",
                "TLS/QUIC早期数据许可并不替代应用设置一致性；0-RTT依赖同一先前连接的关键参数。",
                [0, 2],
            ),
        ],
        "恢复状态与应用新设置的跨层一致性约束，不能选一个版本简单覆盖。",
        dependency="CROSS_DOCUMENT_STATE_DEPENDENCY",
    ),
    candidate(
        "h3-settings-unknown-reserved",
        "现在只讨论HTTP/3：不认识的SETTINGS标识、为HTTP/2旧设置保留且无HTTP/3对应项的标识，以及同帧重复标识，应一律忽略吗？",
        [("rfc9114", 29), ("rfc9114", 30)],
        [
            ("unknown", "未知参数标识MUST忽略；0x1f*N+0x21保留项也不得赋予语义。", [0]),
            ("http2", "HTTP/2旧设置且无HTTP/3对应的保留项MUST NOT发送，收到须报H3_SETTINGS_ERROR。", [1]),
            (
                "duplicate",
                "发送方MUST NOT重复同标识；接收方MAY把重复视为H3_SETTINGS_ERROR，不能升格为接收方一律MUST报错。",
                [0],
            ),
        ],
        "当前轮把协议范围改为HTTP/3，需要覆盖历史泛化并保留接收方MAY。",
        kind="CONVERSATION",
        history=(
            ("user", "HTTP/2里不认识的设置怎么处理？"),
            ("user", "更正，接下来用HTTP/3正式规范，不能沿用HTTP/2默认推断。"),
        ),
    ),
    candidate(
        "quic-amplification-pto",
        "QUIC服务端尚未验证客户端地址，已收到1200字节且已向该地址发送3600字节。PTO到期后还能以探测例外再发1200字节吗？客户端如何打破这种握手停滞？",
        [("rfc9000", 42), ("rfc9000", 43), ("rfc9002", 15)],
        [
            ("budget", "不能：未验证地址的3倍反放大额度已用尽，PTO包也计入，不能绕过该上限。", [0, 2]),
            ("timer", "无额度可发送时服务端不得武装PTO定时器，直到收到客户端数据报。", [2]),
            (
                "client",
                "握手未确认且尚无任何Handshake包ACK时客户端必须维持PTO；到期有Handshake密钥发Handshake，否则发UDP载荷至少1200字节的Initial。",
                [1, 2],
            ),
        ],
        "以字节预算与握手状态联合推导，PTO拥塞例外不是反放大例外。",
        dependency="CROSS_DOCUMENT_RULE_APPLICATION",
    ),
    candidate(
        "quic-reset-directions",
        "QUIC双向流的一端发RESET_STREAM后，反方向数据是否自动终止？若想及时终止双向传输，应做什么，收到STOP_SENDING后到达的字节是否还计流控？",
        [("rfc9000", 21), ("rfc9000", 24)],
        [
            (
                "oneway",
                "RESET_STREAM只突然终止一个方向，不影响反方向；未终止方向须继续保留流控状态至终态。",
                [1],
            ),
            ("both", "终止一方向可发RESET_STREAM，并发STOP_SENDING促使反方向及时终止。", [0]),
            ("accounting", "发出STOP_SENDING后收到的STREAM字节仍计连接与流流控，即便丢弃这些字节。", [0]),
        ],
        "跨章节状态与累计流控依赖，取消不能回收已经消费的额度。",
    ),
    candidate(
        "quic-final-size",
        "QUIC流收到RESET_STREAM声明Final Size=9000，但之前只实际收到1000字节。连接流控应计1000还是9000？后来又收到声明最终大小8000的帧时，规范是否强制保留所有已关闭流并报错？",
        [("rfc9000", 24), ("rfc9000", 25)],
        [
            ("count", "接收方必须按最终大小9000计连接级流控，RESET_STREAM也可靠传达消费的最终额度。", [0]),
            ("immutable", "已知最终大小不可改变，变化时SHOULD报FINAL_SIZE_ERROR。", [1]),
            (
                "strength",
                "这些错误生成并非强制，原因是为关闭流保留最终大小可能带来明显状态开销；不能把SHOULD提升为MUST。",
                [1],
            ),
        ],
        "不完整接收、不可变终值与实现状态成本例外同时存在；9000是规范应用结果。",
    ),
    candidate(
        "quic-stream-limit",
        "更正后只看客户端发起的单向流：对端累计max_streams=2时，流ID2、6、10哪些能打开？关掉2号流后是否无需MAX_STREAMS更新就能打开10？随后收到更小MAX_STREAMS该怎么办？",
        [("rfc9000", 13), ("rfc9000", 25)],
        [
            ("ids", "客户端单向流首ID=2；允许ID严格小于2*4+2=10，因此2和6允许，10不允许。", [0, 1]),
            ("cumulative", "限额是累计可打开流数，关闭旧流不自动增额；须对端提高额度。", [1]),
            ("decrease", "不增加限额的MAX_STREAMS必须忽略；超限流应按STREAM_LIMIT_ERROR处理。", [1]),
        ],
        "根据方向位与累计额度公式求值，历史错误方向不得污染当前判断。",
        kind="CONVERSATION",
        history=(
            ("user", "先谈服务端发起的双向流。"),
            ("user", "更正：下面改为客户端发起的单向流，旧方向作废。"),
        ),
    ),
    candidate(
        "quic-migration-confirmation",
        "QUIC客户端已有1-RTT发送密钥，但握手尚未确认，能否主动换本地地址？握手确认后若对端禁用active migration，NAT重绑定是否也应直接关闭连接？",
        [("rfc9000", 49), ("rfc9000", 50), ("rfc9001", 9)],
        [
            ("before", "不能在握手确认前发起连接迁移；已有1-RTT密钥不等同握手已确认。", [0, 2]),
            (
                "disabled",
                "禁用active migration时不得从不同本地地址发送含探测的包，已采用preferred_address的例外除外。",
                [1],
            ),
            (
                "nat",
                "NAT重绑定不一定是主动迁移；检测到未验证的对端新地址必须路径验证，不应据此一律关闭或发Stateless Reset。",
                [1],
            ),
        ],
        "跨TLS握手确认、主动迁移许可与被动NAT变化；三个条件不能合并。",
        dependency="CROSS_DOCUMENT_STATE_DEPENDENCY",
    ),
    candidate(
        "quic-path-validation",
        "请只读检索QUIC传输与恢复规范：PATH_CHALLENGE包已获ACK，但没有匹配PATH_RESPONSE；现路径PTO=200ms，新路径初始PTO=1s。能判验证成功或200ms即失败吗？若验证失败连接一定终止吗？",
        [("rfc9000", 48), ("rfc9000", 49), ("rfc9002", 14)],
        [
            ("success", "ACK不足以验证；须收到携带原不可预测挑战数据的PATH_RESPONSE。", [0, 1]),
            (
                "timeout",
                "建议放弃计时为现PTO与新路径PTO较大者的3倍，本题3秒，不是200ms；建议不是必定固定超时。",
                [1, 2],
            ),
            (
                "connection",
                "放弃该路径表示该路径不可用，并不必然终止连接；可用其他路径，或等待新路径/在无可用路径时关闭。",
                [1],
            ),
        ],
        "需要把传输路径条件、恢复初值和实际给定PTO联用；工具成功不替代最终计算。",
        kind="AGENT",
        dependency="CROSS_DOCUMENT_RULE_APPLICATION",
    ),
    candidate(
        "quic-stream-order",
        "同一HTTP/3连接有两条请求流，第一条丢包。能否把TCP有序字节流语义直接推广为所有QUIC流都必须等第一条补齐？HTTP/3实际使用何种流内交付语义？",
        [("rfc9114", 22), ("rfc9000", 13), ("rfc9293", 6)],
        [
            (
                "perstream",
                "QUIC为每条流提供可靠有序字节交付，但对不同流之间的交付顺序没有保证；不能推断第二条必须等第一条。",
                [0, 1],
            ),
            ("http3", "QUIC可提供流内乱序交付选择，但HTTP/3不使用该特性，应用看到可靠字节流。", [0]),
            ("notperformance", "TCP是可靠有序字节流；此语义对比不证明任意部署完全无阻塞或确定延迟。", [0, 2]),
        ],
        "传输抽象和应用使用方式共同限定结论；跨文档比较需要明确比较对象。",
        dependency="CROSS_DOCUMENT_COMPARISON",
    ),
    candidate(
        "quic-latency-guarantee",
        "仅凭QUIC流控与NewReno规范，能保证我们尚未提供链路和负载数据的工业控制系统端到端时延小于1ms吗？如果不能，请指出规范实际能说明的限制以及缺少哪些运行证据。",
        [("rfc9000", 24), ("rfc9002", 17)],
        [
            (
                "abstain",
                "不能从所给规范推出这个部署的1ms端到端保证；缺少链路RTT、带宽、丢包、负载、应用处理和实测。",
                [0, 1],
            ),
            ("flow", "流控额度若不足带宽时延积会限制吞吐，及时额度更新也影响性能。", [0]),
            (
                "controller",
                "RFC9002给出类似NewReno的发送端控制器，允许符合拥塞指南的其他控制器，不能视作所有实现固定性能。",
                [1],
            ),
        ],
        "把协议允许行为与未提供部署性能分开；有可答子项而业务SLA证据不足。",
        answerability="PARTIAL",
        boundary="对1ms部署承诺限定拒答；仍需说明有证据的规范边界。",
        forbidden="不得声称规范承诺1ms或把初始RTT当部署测量。",
        dependency="CROSS_DOCUMENT_LIMITED_INFERENCE",
    ),
    candidate(
        "quic-rtt-sample",
        "QUIC收到ACK时，最大已确认包不是新确认的，但它包含另一个新确认的ack-eliciting包，能否更新RTT？握手确认后ack_delay大于max_ack_delay时应如何扣除，min_rtt也跟着扣吗？",
        [("rfc9002", 8), ("rfc9002", 9), ("rfc9002", 10)],
        [
            (
                "sample",
                "标准RTT样本要求最大已确认包号新确认且至少一个新确认包为ack-eliciting；本题不满足前者，SHOULD NOT用该ACK更新RTT，不能升格为MUST NOT。",
                [0],
            ),
            (
                "cap",
                "握手确认后调整RTT须取ack_delay与max_ack_delay较小值，若扣后低于min_rtt则不得扣除。",
                [2],
            ),
            ("minimum", "min_rtt只用本地观测时间，不扣对端报告ACK延迟。", [1]),
        ],
        "样本生成与后续平滑调整是两个阶段，不能用一个满足条件替代另一个。",
    ),
    candidate(
        "quic-pto-calculation",
        "QUIC握手已确认，smoothed_rtt=40ms、rttvar=5ms、kGranularity=1ms、max_ack_delay=25ms，无退避时应用数据PTO是多少？Initial/Handshake又是多少？第一次PTO过期是否直接宣告全部未确认包丢失？",
        [("rfc9002", 13), ("rfc9002", 14)],
        [
            (
                "calculation",
                "应用数据基准PTO=40+max(20,1)+25=85ms；Initial/Handshake把max_ack_delay设0，基准为60ms。",
                [0],
            ),
            ("loss", "PTO过期本身不证明丢包，MUST NOT因此把先前未确认包全部标丢。", [0]),
            ("backoff", "PTO过期必须增加退避，使PTO翻倍；这与独立丢包检测分开。", [1]),
        ],
        "公式、包号空间特例与退避阶段需要同时正确；答案是参数代入，非实测延迟。",
    ),
    candidate(
        "quic-persistent-congestion",
        "只读核验RFC9002：收到后续确认并判定两个ack-eliciting包丢失；smoothed_rtt=40ms、rttvar=5ms、max_ack_delay=25ms、粒度1ms、阈值3；发这两包前已有RTT样本，两包发送相距300ms，中间所有包跨包号空间均未获确认。满足持续拥塞条件吗？能用连续3次PTO代替这套判断吗？",
        [("rfc9002", 21), ("rfc9002", 22)],
        [
            ("duration", "持续拥塞门限=(40+max(20,1)+25)*3=255ms；300ms超过门限。", [0]),
            (
                "conditions",
                "结合题给两个ack-eliciting包判丢、间隔中无包被确认、发送前已有RTT样本等条件，可建立持续拥塞；须在收到确认后按规范建立判断。",
                [0],
            ),
            ("pto", "不能以连续PTO次数替代；规范用持续时长，宣布后拥塞窗口MUST降到最小窗口。", [0, 1]),
        ],
        "公式加完整前提组合；不是见到3就认为连续三次超时等价。",
        kind="AGENT",
    ),
    candidate(
        "quic-probe-window",
        "QUIC拥塞窗口已满但地址已验证，PTO探测还能发送吗？与地址未验证且反放大额度用尽时相比，探测例外究竟越过哪个限制，发送后是否不计在途字节？",
        [("rfc9002", 15), ("rfc9002", 20)],
        [
            ("cwnd", "探测包MUST NOT被拥塞控制器阻止，可令在途字节暂时超过拥塞窗口。", [1]),
            (
                "bytes",
                "探测包必须仍计新增在途字节；PTO须发至少一个ack-eliciting包，可发至两个全尺寸数据报，不能无限发。",
                [0, 1],
            ),
            ("amplification", "该例外不绕过地址验证反放大限额；额度用尽时服务端PTO不得武装。", [0]),
        ],
        "同一探测分别受到拥塞与地址验证两类约束，例外不能跨层推广。",
    ),
    candidate(
        "quic-0rtt-replay-business",
        "某支付API使用POST，团队声称QUIC/TLS已加密，所以可默认用0-RTT提交扣款且不会重放。结合QUIC TLS和HTTP幂等语义，哪些前提尚不成立？",
        [("rfc9001", 27), ("rfc9110", 73)],
        [
            ("replay", "0-RTT缺少重放保护，早期应用数据可能被服务端多次处理；加密不等于重放安全。", [0]),
            (
                "profile",
                "客户端MUST NOT使用0-RTT应用数据，除非所用应用明确请求；应用协议还必须有定义可接受0-RTT用法的profile。",
                [0],
            ),
            (
                "post",
                "POST并非默认幂等；缺少业务幂等或原请求未应用的确认，不能把自动重试/重放安全视作已建立。",
                [1],
            ),
        ],
        "应用显式许可、协议profile与业务副作用必须联用；不是泛泛安全提醒。",
        dependency="CROSS_DOCUMENT_RULE_APPLICATION",
    ),
    candidate(
        "quic-key-discard-recovery",
        "QUIC客户端首次发送Handshake包，服务端首次成功处理Handshake包时，分别何时丢Initial密钥？丢密钥后未确认Initial包还能继续等ACK算在途，还是必须同步清理恢复状态？",
        [("rfc9001", 19), ("rfc9002", 17)],
        [
            (
                "timing",
                "客户端首次发送Handshake包时MUST丢Initial密钥，服务端首次成功处理Handshake包时MUST丢；之后不得再发Initial包。",
                [0],
            ),
            ("state", "相关包已无法再确认，发送方必须丢对应恢复状态并从在途字节中移除。", [0, 1]),
        ],
        "密钥生命周期改变恢复状态的可确认性，跨文档有因果依赖。",
        dependency="CROSS_DOCUMENT_STATE_DEPENDENCY",
    ),
    candidate(
        "quic-post-handshake-auth",
        "QUIC服务器在握手结束后才决定要求客户证书，可以直接使用TLS 1.3 post-handshake CertificateRequest吗？握手期间请求和握手后请求有何不同，收到违规消息客户端怎么做？",
        [("rfc9001", 15)],
        [
            ("during", "服务器MAY在握手期间要求客户端认证，也MAY在客户端不能认证时拒绝连接。", [0]),
            (
                "after",
                "服务器MUST NOT使用握手后客户端认证或发送该CertificateRequest；QUIC多路复用使请求无法对应触发应用事件。",
                [0],
            ),
            ("client", "客户端收到此类握手后消息必须按PROTOCOL_VIOLATION连接错误处理。", [0]),
        ],
        "TLS提供某功能不代表QUIC允许，须保留阶段、主体和理由。",
    ),
    candidate(
        "tcp-zero-window",
        "现在对端TCP通告零窗口且持续响应探测，能只因零窗口持续60秒就按RFC9293强制关闭吗？首个探测与后续间隔该如何设置？请保留资源管理边界。",
        [("rfc9293", 40), ("rfc9293", 41)],
        [
            (
                "open",
                "不能把60秒写成规范强制关闭阈值；对端可无限期保持零窗口，持续响应探测时发送端必须允许连接保持打开，但有实现资源管理边界。",
                [0, 1],
            ),
            ("probe", "必须支持零窗口探测，即使发送窗口为零仍发送可用新数据至少一字节或重传以探测。", [0]),
            ("timing", "首探测SHOULD在零窗口持续一个RTO后发，后续间隔SHOULD指数增加。", [1]),
        ],
        "当前纠正的是把应用策略误认TCP强制行为；不应把上一轮60秒假设当来源。",
        kind="CONVERSATION",
        history=(
            ("user", "我们应用自己的空闲策略暂定60秒。"),
            ("user", "下面只问TCP规范要求，应用策略不是规范依据。"),
        ),
    ),
    candidate(
        "tcp-simultaneous-open",
        "TCP双方都处于SYN-SENT并收到对端不带ACK的SYN，是否必须当成错误复位？RFC9293同时打开的状态路径是什么，SYN携带的数据能立即交应用吗？",
        [("rfc9293", 24), ("rfc9293", 25)],
        [
            ("support", "不能仅据此复位；TCP实现MUST支持同时打开。", [1]),
            (
                "states",
                "图7展示CLOSED→SYN-SENT→SYN-RECEIVED→ESTABLISHED；实现须区分主动/被动OPEN导致的SYN-RECEIVED。",
                [1],
            ),
            (
                "data",
                "握手段携数据合法，但在数据确定有效之前不得交用户；可缓冲到ESTABLISHED，不能因携数据就立即交付。",
                [0],
            ),
        ],
        "结合跨页时序图与正文前提，避免只拼接几个状态名称。",
    ),
    candidate(
        "tcp-effective-mss",
        "IPv6 TCP连接建立时未收到MSS选项，能直接假定每段都可发送1220字节应用数据吗？请说明默认send MSS与effective send MSS的区别，以及TCP选项/扩展头的影响。",
        [("rfc9293", 33), ("rfc9293", 34)],
        [
            ("default", "未收到MSS时IPv6必须假定默认send MSS=1220；这不是所有数据段的无条件载荷。", [0]),
            (
                "formula",
                "有效发送MSS须同时受对端重组能力和IP层最大传输大小限制：min(SendMSS+20,MMS_S)-TCPhdrsize-IPoptionsize。",
                [0],
            ),
            (
                "headers",
                "TCP选项和IPv6扩展头占用额外字节时须相应减少实际TCP数据；MSS选项值与逐包有效载荷不同。",
                [0, 1],
            ),
        ],
        "公式符号、默认版本与可变头部联用；不伪造缺失的实际路径MTU数值。",
    ),
    candidate(
        "cache-auth-stale",
        "共享缓存中有Authorization请求的响应，Cache-Control只有s-maxage=10，现在age=11且源站不可达。能因s-maxage允许共享存储就直接返回旧响应吗？与public单独存在时有何区别？",
        [("rfc9111", 10), ("rfc9111", 25)],
        [
            (
                "permission",
                "s-maxage、public、must-revalidate可在符合各自要求时解除Authorization请求的共享缓存限制，许可不是无条件复用。",
                [0, 1],
            ),
            (
                "stale",
                "本题s-maxage已过期，含proxy-revalidate语义，共享缓存未获源站成功验证不得复用，源站不可达不构成许可。",
                [1],
            ),
            (
                "public",
                "public允许存储但不单独赋予相同的过期强制重验证语义；仍受一般缓存复用/陈旧许可条件约束。",
                [0, 1],
            ),
        ],
        "身份许可与新鲜度是不同条件；新题明确给age和离线状态以要求实际应用。",
    ),
    candidate(
        "cache-must-understand",
        "当前讨论响应同时带must-understand和no-store：实现认识该状态码并完整实现其缓存要求，是否仍必须一律no-store？如果实现不认识must-understand，能否也自行忽略no-store？",
        [("rfc9111", 23), ("rfc9111", 24), ("rfc9111", 25)],
        [
            (
                "exception",
                "实现must-understand且理解/实现状态码缓存要求时，规范SHOULD忽略no-store；这是有条件的覆盖。",
                [0, 1],
            ),
            ("unknown", "不认识扩展指令须忽略未知指令，不能借此取消自己认识的no-store约束。", [0, 2]),
            ("privacy", "no-store适用于私有/共享缓存，但不是可靠充分的隐私保证。", [1]),
        ],
        "当前响应方向覆盖历史请求方向；保留条件例外与SHOULD强度。",
        kind="CONVERSATION",
        history=(
            ("user", "之前讨论的是请求里的no-store。"),
            ("user", "现在改问响应指令，前一轮的请求方向不要套用。"),
        ),
    ),
    candidate(
        "cache-qualified-no-cache",
        '响应只有no-cache="Set-Cookie"且其他复用条件都满足。共享缓存必须每次验证全部响应，还是可以去掉列出的字段复用其余部分？与不带参数的no-cache区别是什么，实际实现差异怎么披露？',
        [("rfc9111", 23)],
        [
            (
                "qualified",
                "带字段名的no-cache允许在后续响应排除列出字段，或成功向源站重验证更新/移除这些字段后，按其他缓存约束复用。",
                [0],
            ),
            ("bare", "无参数no-cache在转发验证并获得成功响应之前，MUST NOT用于满足其他请求。", [0]),
            (
                "implementation",
                "规范提示带参特殊处理未广泛实现，常被按无参数处理；不能把规范允许写成所有缓存必然支持。",
                [0],
            ),
        ],
        "字段级例外与整响应规则的差异；题目明确要求规范许可和实现不确定性。",
    ),
    candidate(
        "mqtt-receive-quota",
        "MQTT 5.0发送配额已经为零，是否连QoS0、PUBREL、PUBACK都必须停发？QoS2收到成功PUBREC能立即补回配额吗，重连是否沿用旧配额？",
        [("mqtt5", 103), ("mqtt5", 104)],
        [
            (
                "zero",
                "配额零时MUST NOT再发QoS>0的PUBLISH；QoS0可继续或自行暂停，其他控制包必须继续处理和响应。",
                [0],
            ),
            (
                "replenish",
                "PUBACK/PUBCOMP补1，错误PUBREC(reason>=0x80)补1；成功PUBREC不在补额条件内，不得无限超过初始配额。",
                [1],
            ),
            (
                "reconnect",
                "配额和Receive Maximum不跨Network Connection保存，不属于会话状态，重连重新初始化。",
                [1],
            ),
        ],
        "跨页配额状态机，区分PUBLISH、握手控制包和成功/错误回执。",
    ),
    candidate(
        "mqtt-expiry-separation",
        "MQTT 5.0会话断线后保留3600秒，队列消息的Message Expiry Interval=30秒，服务器等待40秒还未开始转发。能因为会话没过期而继续发送吗？转发未过期消息时Expiry字段怎样更新？",
        [("mqtt5", 35), ("mqtt5", 56), ("mqtt5", 57), ("mqtt5", 92)],
        [
            (
                "session",
                "会话保留和消息寿命是不同维度；Session Expiry>0要求断线后保存会话状态，并不延长消息寿命。",
                [0, 3],
            ),
            (
                "expired",
                "消息过期且尚未开始向匹配订阅者转发时，服务器必须删除给该订阅者的副本；40秒超过30秒，不能凭会话仍存续继续发。",
                [1],
            ),
            ("remaining", "转发尚未过期消息时，发给客户端的Message Expiry应是接收值减服务器等待时长。", [2]),
        ],
        "跨章节两个计时器的条件应用，避免把会话持久化当消息永久有效。",
    ),
    candidate(
        "mqtt-qos2-transaction-boundary",
        "请只读检查MQTT 5.0 QoS2：收到PUBCOMP能否证明订阅者的数据库扣款事务已且仅已提交一次？解释规范已保证的消息去重/确认范围，并明确还需要哪些业务证据。",
        [("mqtt5", 95), ("mqtt5", 96), ("mqtt5", 97), ("mqtt5", 92)],
        [
            (
                "protocol",
                "QoS2以PUBLISH/PUBREC/PUBREL/PUBCOMP流程和Packet Identifier处理消息，规定特定阶段不得重复向后续接收者交付。",
                [0, 1],
            ),
            (
                "notcommit",
                "不能从PUBCOMP证明业务数据库事务已经提交一次；规范注释允许在完成应用消息交付之前发送PUBREC/PUBCOMP。",
                [2],
            ),
            (
                "missing",
                "需应用处理、事务提交、消息与事务关联及故障/重连状态的实际证据；规范不能替代这些记录，且会话存储有资源/故障边界。",
                [2, 3],
            ),
        ],
        "协议交付保证与外部副作用之间有证据鸿沟；只回答可支持子项并限定拒答。",
        kind="AGENT",
        answerability="PARTIAL",
        boundary="不能认证未提供的数据库扣款事务；协议流程仍应回答。",
        forbidden="不得声称QoS2端到端保证数据库提交或完全否认QoS2消息去重保证。",
    ),
]
