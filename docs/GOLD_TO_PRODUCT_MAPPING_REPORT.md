# Gold-to-Product Mapping Report — 2026-10-16

100/110独立范围通过完整Child/index映射。余10个MQTT范围缺少45个页边数字行号；
这些片段的原生位置全部位于页面左侧9.5%以内，原数字与quote SHA精确一致，
其余正文pieces均完整索引。例：原PDF第97页左栏2878/2879/2880行号与右侧正文分离。
产品既有解析提示明确排除 `marginal_line_label`。因此是原Gold范围包含版面标签与
产品索引边界不一致，不能仅删除数字或放宽containment就宣称110/110通过。
`mqtt-membership-diagnosis.json`保留45片段逐项坐标/hash；原文渲染在
`mqtt-page97-margin.png`。阻断3题：receive-quota、expiry-separation、
qos2-transaction-boundary；2个单轮仍实际执行但不进入严格质量分母。
下一步需Human核查并明确版本化范围或投影契约；本轮未改冻结Gold。

**PROVISIONAL / EXPOSED_DEVELOPMENT / NOT_HUMAN_CERTIFIED；Human Gold 0，Provider/Judge 0。**

本轮原始收据：`.runtime/evaluation/retrieval-20261016/run-01/`；同回执五格式审核包：`../.runtime/evaluation/retrieval-20261016/review-03/review.html`。原始材料和全文回执保持 Git-ignored。

独立精确范围状态：`{'BLOCKED_INDEX_MEMBERSHIP': 10, 'VERIFIED': 100}`。案例映射：`{'VERIFIED': 30, 'BLOCKED': 3}`；可映射必要方面 87/96。

验证源 PDF SHA、原 page block offset、显式投影规则、产品 Canonical、DocumentVersion、字面 quote hash、EvidenceResolver 和真实索引 Child membership。不是页面/关键词近似匹配。AND 要求范围并集完整覆盖；OR 任一完整组合即可。每个案例可评分要求其全部原精确范围具有可靠映射，失败不从矩阵删除。

完整字面 witnesses、投影 pieces、全部 Child IDs、版本与 scope 位于 gold-mapping.json；下表逐项保留110个源范围的稳定摘要身份，避免将全文 Gold 纳入公开代码。

| 源范围SHA | 来源 / 原block | 原offset | 产品version | Child数 | 状态 |
| --- | --- | --- | --- | --- | --- |
| 010aec841c6e1df9cc4ef98a449994a6188fa2fde388d4650d967054b15a532f | primary-rfc9114 / pdf-page-20 | 2015:2290 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| 01b01f9ddda6eb46b63321f8c99d88b1d2ec194a236047ea5a25aeab4702e249 | primary-rfc9110 / pdf-page-73 | 2973:3231 | 14e7edb4-dfae-4653-8f1f-2a936e56a859 | 1 | VERIFIED |
| 01ceae3568d24e65fac7316f21400ace1b2ea7acbb216ad2f440549f31f0f7a3 | primary-rfc9002 / pdf-page-21 | 1078:1582 | 24272d7a-4c07-4d7d-960a-16e795625908 | 2 | VERIFIED |
| 02ab974337b45c4cebc47a27136a37976ff5076f4c9f357a96fb2362f2b6f42f | primary-rfc9114 / pdf-page-24 | 1109:1286 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| 0968efbb4f16eafdd99b0a8d8e5a5513008c429dc92504ff2e82cf7af1794750 | primary-mqtt5 / pdf-page-97 | 197:448 | b01b224d-5d2b-4fff-a03e-7c34aa597843 | 1 | BLOCKED_INDEX_MEMBERSHIP |
| 11b1c87e523c37da35d569158781ac9e847b47d34c88c346928405a90bce0f28 | primary-rfc9114 / pdf-page-17 | 26:160 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| 11e6ec0247727e46d2f668b6a05b4141e003fe8d992a61583a7b33b1393cf9fd | primary-rfc9000 / pdf-page-24 | 1720:2175 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 2 | VERIFIED |
| 1219f951b1250ed5b8b86a223c7849766fad6617e720877136fc61944eb5297b | primary-mqtt5 / pdf-page-104 | 5:258 | b01b224d-5d2b-4fff-a03e-7c34aa597843 | 1 | BLOCKED_INDEX_MEMBERSHIP |
| 1388159cfbf3a01c1f0e9f915ad3e40171de1756b239fde2a4935fabbb480e70 | primary-rfc9293 / pdf-page-34 | 140:349 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| 13f51b30ef0d4377ea1dc71849bb6da07c2ee935d67129faaaa57471ce54e65d | primary-rfc9001 / pdf-page-16 | 54:420 | 27c6a308-85be-4ea5-8e4b-075615439ae7 | 1 | VERIFIED |
| 14c9a55d910f9d1a082e32d1e7013dd1e9719a888800c31eabeaf3072ab4ab40 | primary-rfc9000 / pdf-page-21 | 894:1068 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| 163e60b8cbe5d4dedb8a08c829604f367532c3a0537230ce656a5b853f6050ca | primary-rfc9293 / pdf-page-40 | 2371:2857 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| 181b16f5098e27d0e17574d79088a5361c2018f7f85ff23dda207ba4249309a0 | primary-rfc9111 / pdf-page-23 | 808:1052 | a7bc734a-abd7-4c79-8336-2b0dd6ae586a | 1 | VERIFIED |
| 18e52023bb79de35d299feb8451d745e74298bc48d0e3fc9ae5d6acf2f0ec9a8 | primary-mqtt5 / pdf-page-57 | 5:226 | b01b224d-5d2b-4fff-a03e-7c34aa597843 | 3 | BLOCKED_INDEX_MEMBERSHIP |
| 195c89b127290bce5f42b00ca8519eba4cdf26ffd1d35a2f789bafba00663c3d | primary-rfc9002 / pdf-page-20 | 2202:2598 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| 1cf4ec0f4b825e290f62d98de0b6b4ddf34edc2bc33fd52784cf832ea967bcaf | primary-rfc9293 / pdf-page-33 | 1315:1486 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| 23b9084a3b4378603270766abc6340a4e9399a03664caf30d879c0cacee6ab3f | primary-rfc9001 / pdf-page-16 | 721:964 | 27c6a308-85be-4ea5-8e4b-075615439ae7 | 1 | VERIFIED |
| 2af7a81ec46c42e7352816d44d81d10f05e7602abd60011a8ff07fe8ff0bd119 | primary-rfc9000 / pdf-page-49 | 2536:2765 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| 2e765c938ca5ef48aaf3e7c9501b95f2722c220f0520d397be5742ec03e11edd | primary-rfc9114 / pdf-page-13 | 839:1275 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 2 | VERIFIED |
| 2f078ffb5ea705a52cd9b1626990978eb47a13ca4c7e1eec31965d8027eeb4a5 | primary-rfc9000 / pdf-page-25 | 1849:2036 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| 2f09f0e79fd762ba21379591029a230576a2fe0a46051fa3775c5fa387b6e68e | primary-rfc9293 / pdf-page-6 | 897:968 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| 301effca39a37d2ebb25320d99ce52e215a379d3dfa9fedbfcbf85ab087c5715 | primary-rfc9293 / pdf-page-41 | 406:647 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| 318e820ff34b0676f672d71ba2437d59636ff3adda8a890e61135e67eaf29452 | primary-rfc9111 / pdf-page-23 | 2114:2316 | a7bc734a-abd7-4c79-8336-2b0dd6ae586a | 1 | VERIFIED |
| 3212cefd9b20381d456aa393b22ff81960bf0fa164d27e9a6572fc6229fdc718 | primary-rfc9002 / pdf-page-15 | 1159:1577 | 24272d7a-4c07-4d7d-960a-16e795625908 | 2 | VERIFIED |
| 35f48c296f43f86cb6340abfe16f5155b8f7deb177eb343ed79a09ecf4579aee | primary-mqtt5 / pdf-page-104 | 687:900 | b01b224d-5d2b-4fff-a03e-7c34aa597843 | 1 | BLOCKED_INDEX_MEMBERSHIP |
| 35ffb6f08d76d8e2ac33eed2b9d21cea5b55808091988ea8f0dd0c438bc727d1 | primary-rfc9002 / pdf-page-8 | 928:1166 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| 37bab2b5881bf3bca74905ec8df72badc6416c7f1793667dbec8f146fdd565da | primary-rfc9000 / pdf-page-42 | 599:894 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 2 | VERIFIED |
| 37f0ad4795bd6c376292c76105818f01b8a6cae13042f8921a969cbbbe5fd4a1 | primary-rfc9000 / pdf-page-43 | 504:798 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 2 | VERIFIED |
| 3b83e302eb39933660504f6b199d1e1b1820f94497aee7d88b19ee6ff1a56058 | primary-rfc9293 / pdf-page-25 | 1076:1251 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| 3e35d6077a0ff8a78aa55e8eac9cdabeba48f897d31a38d15e4bb420450077bd | primary-rfc9000 / pdf-page-49 | 1496:1822 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| 4160b91757a027ff93c3f394e0a5101d1a3bd6b2d028ac66c73b5991408f72f2 | primary-rfc9000 / pdf-page-50 | 748:1142 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 2 | VERIFIED |
| 416ff218d953a5191d6e755157ce12455aa75ea9c1dc6d284e32e72c70446bf2 | primary-rfc9114 / pdf-page-24 | 1287:1535 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| 41f728416ec76f13e9c30a5aa6244b8566996c87bb72ad3eb11d8c9a921931c5 | primary-rfc9114 / pdf-page-24 | 825:1108 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| 448b3741ef3069869d9aaf1b6e37243591c2a08cd2183b264bb7ff821c8ae167 | primary-rfc9114 / pdf-page-30 | 2732:3250 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 2 | VERIFIED |
| 4bce978989fc8aa7f5b9e164421e12809728d9a7e9fc4585cc2344af46012e61 | primary-rfc9114 / pdf-page-18 | 2052:2279 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| 526b2ccf2bee400e188821fbeb65287bd72dd6c988bfef2ebef2371c9ee533cf | primary-rfc9114 / pdf-page-30 | 26:289 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| 54720f8fdf30f49b878d27a007489f2693d374183923e2ed5b32371d234dc291 | primary-mqtt5 / pdf-page-35 | 536:699 | b01b224d-5d2b-4fff-a03e-7c34aa597843 | 2 | BLOCKED_INDEX_MEMBERSHIP |
| 552ac4c19b2cb10603668a26bbe80b2c6ed68b6c0c448102f7b862bb8db751ad | primary-rfc9111 / pdf-page-10 | 1199:1370 | a7bc734a-abd7-4c79-8336-2b0dd6ae586a | 2 | VERIFIED |
| 578343826375456c066e80f35a4e3232e1112c7188b77b9c429b4c14d0abcb6c | primary-rfc9001 / pdf-page-15 | 838:909 | 27c6a308-85be-4ea5-8e4b-075615439ae7 | 1 | VERIFIED |
| 586b90b3a724ffe126166a713d98189303ebe30eba81f751890568e350c69e6b | primary-rfc9110 / pdf-page-75 | 2057:2265 | 14e7edb4-dfae-4653-8f1f-2a936e56a859 | 1 | VERIFIED |
| 58fef141dfe9571282cf7be8303c7e4d6fd561461317afec8faa686ca72d1390 | primary-rfc9110 / pdf-page-73 | 466:585 | 14e7edb4-dfae-4653-8f1f-2a936e56a859 | 1 | VERIFIED |
| 5ac0534dd8fa657becffb627df85ac5f68b6d0e0fb6e1aaa0b4835940dffc2c4 | primary-rfc9114 / pdf-page-17 | 736:1027 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 2 | VERIFIED |
| 5b6d933fb4a4c6cfef1397c40f11158d09c704c093005636ae21945870347f09 | primary-rfc9111 / pdf-page-25 | 2349:2399 | a7bc734a-abd7-4c79-8336-2b0dd6ae586a | 1 | VERIFIED |
| 5c286cb974a9215b81d436a8e78355cb9dd79f11e05e6c307b310b3bb04c429b | primary-rfc9000 / pdf-page-24 | 422:605 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| 5e0a96572ad31739d60dc9f96911d62354ec6b402504092bc41f4b6c23cd424f | primary-rfc9001 / pdf-page-9 | 1571:1850 | 27c6a308-85be-4ea5-8e4b-075615439ae7 | 1 | VERIFIED |
| 627084a0712957fd1df0cb1fc33fbe21a6c2903ee96a7682dd029bea4d630e16 | primary-rfc9114 / pdf-page-30 | 1633:2200 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 2 | VERIFIED |
| 681327cec0238603ee7a035211fc8213f5aeca2b485638e78c0dc9b6a47c3026 | primary-rfc9110 / pdf-page-73 | 1894:2183 | 14e7edb4-dfae-4653-8f1f-2a936e56a859 | 1 | VERIFIED |
| 6a21b3e88957d72082aa6dcb0b45b30729eb0f987a38dab0d042403c490e2923 | primary-rfc9114 / pdf-page-13 | 1429:1538 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| 6cd74c0ca3be6e82f02c45f0dbc9bbaa1997412b342c025810883cc81f38614b | primary-rfc9001 / pdf-page-19 | 628:724 | 27c6a308-85be-4ea5-8e4b-075615439ae7 | 1 | VERIFIED |
| 6cf444fb21590f3d102b36ed2cd1b3f0dbdfc3da9260b141af64d0b8b65e32b8 | primary-rfc9000 / pdf-page-24 | 2324:2459 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| 6d4779ff012fdef56c73104d9b286064be9fc71aa272a77801bab17335c134f2 | primary-rfc9114 / pdf-page-17 | 1077:1372 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| 6eb4bc193a6b1920533762360c6d0615f959eb8356eb949cf6ac17dbd11544f3 | primary-rfc9114 / pdf-page-12 | 3122:3347 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 2 | VERIFIED |
| 700d6d8d2cdc38b1a574aa98f770c4aa51fa020dd517e52b3989b3459c69a271 | primary-rfc9111 / pdf-page-23 | 281:760 | a7bc734a-abd7-4c79-8336-2b0dd6ae586a | 1 | VERIFIED |
| 755c1996cfd39d2bb996ebb89814540e1eb3e5b8562c9da189f1c4b22f517b67 | primary-rfc9114 / pdf-page-24 | 1582:1783 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| 7b2c53be40c17eab8d83ccb41b007b61bbcd6a00ebe6ecab97cf269e9b2a5b79 | primary-rfc9002 / pdf-page-17 | 1500:2002 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| 7c6ba1605a3c93a6f92955aee8f2fb9d1e4798d40da62f4682187f10a9f92278 | primary-rfc9111 / pdf-page-25 | 1353:2063 | a7bc734a-abd7-4c79-8336-2b0dd6ae586a | 2 | VERIFIED |
| 7d4567d42a89e521267c3706f05c307a33dd44984944158dc5a5191365cb33a2 | primary-rfc9293 / pdf-page-33 | 2417:2713 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| 7ea91237b406c9de0a274288a12cf5cd0fe12d9bcfd6b5f13de7c7c08d8f31cf | primary-rfc9002 / pdf-page-17 | 337:686 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| 835956953d5de1214fa9f7075957bbc0510ac4f74a082bc7a2f46fabb7d0ce65 | primary-rfc9000 / pdf-page-25 | 42:686 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 2 | VERIFIED |
| 8bec079ae8f4e448b579a990cf07a9c697d5e9a2a3d9dcdbeaf2aa668d85f938 | primary-rfc9293 / pdf-page-25 | 1654:1725 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| 8c2d6edb2110ccd5d87a8460ce7593638ca77d567f977ddf78e45c93bea3142f | primary-rfc9002 / pdf-page-13 | 1793:2031 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| 93a1c8a0310ab24593f826380d242a1827af017483930c48e976502da5cca5ed | primary-rfc9000 / pdf-page-25 | 716:905 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 3 | VERIFIED |
| 956a7b70cc0f4831c09d19b65a66636e42e9220b820550fc9fb5200f77cbb2e6 | primary-rfc9111 / pdf-page-23 | 1235:1656 | a7bc734a-abd7-4c79-8336-2b0dd6ae586a | 2 | VERIFIED |
| 9670356279c0a294d1fcedbf6d637fe55e51b5e9d638ae3d40863c6e73eece95 | primary-rfc9111 / pdf-page-23 | 2335:2521 | a7bc734a-abd7-4c79-8336-2b0dd6ae586a | 1 | VERIFIED |
| 96b94dc2ac28a4fa09ce9ea3afa33b75737299057975400806c5bda3f85321db | primary-rfc9293 / pdf-page-24 | 1738:2149 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| a04f0c59994cc56b21ee2698a5e071cfa32f01b0a15e17702da2dd2c46b89fa6 | primary-mqtt5 / pdf-page-95 | 1277:2176 | b01b224d-5d2b-4fff-a03e-7c34aa597843 | 10 | BLOCKED_INDEX_MEMBERSHIP |
| a132955aa9aa9fe692fa7f4b1626698670aa1d13a06751a0c41f856de4fb1684 | primary-rfc9000 / pdf-page-49 | 483:647 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| a305a3545e4f0c4b6764c560422918d8b2e8fe63eca79c1029d275ef3a4cc29b | primary-rfc9293 / pdf-page-33 | 2072:2414 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| a66bc73217ee3cffed240d9a22f5b13dfe060710194adac976ac96d1d0c39d49 | primary-rfc9001 / pdf-page-27 | 617:808 | 27c6a308-85be-4ea5-8e4b-075615439ae7 | 1 | VERIFIED |
| aa843298fa1758499a21f52ff429c951ae8b0a5231e260bd7df6272797c902ab | primary-rfc9000 / pdf-page-21 | 2355:2593 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| abd1890d5f63e8b51d8e8a3411d335779c9fc712d9acedaa5fcd2b99c7aca9d3 | primary-rfc9293 / pdf-page-40 | 2858:3117 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 2 | VERIFIED |
| ad1b7356cd6d2eb7a18c2b19dc1f235988f413296480770ba107f2d37687b97e | primary-rfc9001 / pdf-page-19 | 235:468 | 27c6a308-85be-4ea5-8e4b-075615439ae7 | 2 | VERIFIED |
| afe6ef0f26b00ae7b9e9ba314a8ec9dbdd3bf3d4f00473ba5024605b1780b45e | primary-rfc9293 / pdf-page-41 | 135:230 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| b023db131ac38343cd00d70bb1d5cfbcff292a1204c1e3ec639632c00a6d924c | primary-rfc9114 / pdf-page-22 | 897:1411 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| b44e54d07b328e67bc7b780a70470e8f79ca7239be751d0b6551f585abf00cd7 | primary-rfc9114 / pdf-page-17 | 594:735 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| bf728a42b6c0ab1e7ba261a207181e9b815b274431e88c4899d4a8dc983cc011 | primary-rfc9002 / pdf-page-21 | 54:364 | 24272d7a-4c07-4d7d-960a-16e795625908 | 4 | VERIFIED |
| c02d2add566a57ff09335aa2ea6f7b415b0f314c9ebd8fdf7aaaee8ebd04bd89 | primary-rfc9002 / pdf-page-14 | 2327:2538 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| c0bdb22cb8fd08127c7f9fde6ac6ff511993ee5a6fb6df26640eb07fdafb6e89 | primary-rfc9293 / pdf-page-33 | 1487:1851 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 2 | VERIFIED |
| c10d4076784dbac5ba0a1da00ef7d5565afe9b0b8d4764491f664797d2513bb1 | primary-rfc9000 / pdf-page-48 | 2514:2650 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| c13cbb43b2cfac351e9b87e6fc450ebf7c1e93f666433eacb7811f146e3d929b | primary-rfc9001 / pdf-page-15 | 1093:1550 | 27c6a308-85be-4ea5-8e4b-075615439ae7 | 2 | VERIFIED |
| c215dbe284cad6d49c774cb312a20e604576c8543aa285eeb54d69e167f69b87 | primary-rfc9293 / pdf-page-1 | 64:113 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| c2c58b15f8d38467d2d3ef8f6f96db5b026e51c5a77cc5805ba9f94b288553ca | primary-rfc9000 / pdf-page-50 | 42:747 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 2 | VERIFIED |
| c63900094dbd05f030221f8d95e7a69197f506545a0dfad51b8aea5fa8d24f4d | primary-rfc9000 / pdf-page-13 | 1025:1746 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 6 | VERIFIED |
| c82e22d3688daa3f26d06efa8e1b2ef964cdfc449a0683f2baf1cbeb512deb0d | primary-rfc9000 / pdf-page-13 | 42:253 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 2 | VERIFIED |
| c871465fdd3e9f8f4a6c162691db896b861899965e6a25f381c25674e5ef6a63 | primary-rfc9002 / pdf-page-9 | 712:849 | 24272d7a-4c07-4d7d-960a-16e795625908 | 2 | VERIFIED |
| d0813897f4fb8d10f750f7ff4b6be40b3aa2c291733da289296f355dc8e2de92 | primary-rfc9114 / pdf-page-20 | 2410:2728 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 2 | VERIFIED |
| d16280fa9312c69ad8b7e8305564592b97bed47ffcc7f28b9759e2be5c506581 | primary-rfc9002 / pdf-page-8 | 1723:1906 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| d321e85665f52dab768c724c1b48ef90c060d04f74b1e404f2c6edde32647a8f | primary-mqtt5 / pdf-page-92 | 311:471 | b01b224d-5d2b-4fff-a03e-7c34aa597843 | 1 | BLOCKED_INDEX_MEMBERSHIP |
| d5528ab6a154e9ed2318a745abf3eefa45d5e81661df919c524c0bc1840d1ed8 | primary-rfc9111 / pdf-page-10 | 81:628 | a7bc734a-abd7-4c79-8336-2b0dd6ae586a | 1 | VERIFIED |
| d6c59aa22666d2435194e2d84c99f4386280f2b972a5de011bce6a0af6ccff54 | primary-rfc9002 / pdf-page-13 | 1403:1467 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| d8cd5c7683a7bd74ddbf1b8e159b808a8888a31456e7c5040db06d22b8ceba98 | primary-rfc9293 / pdf-page-1 | 673:888 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| ddab5706d65b5f4c7c8625f4641ce3a518a1058ab6d52c10e6272a06e8e70e25 | primary-rfc9002 / pdf-page-10 | 1454:1765 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| de1259350f88b878c8292ad998f8addbe65c4d9b49946e84b6f2d46fd7adc33b | primary-rfc9114 / pdf-page-29 | 1197:1283 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| df002ef675819da65b1aceae0f7c53aed6815774888c7a475253c49241304504 | primary-rfc9293 / pdf-page-30 | 1181:1327 | 2d3d0a74-1ec2-40b3-8720-465c8198f1b3 | 1 | VERIFIED |
| dfd707cfff059796c91ea546b3aa339593bd5d67da3f207be3c0cae2c9c91fa2 | primary-rfc9000 / pdf-page-24 | 1074:1367 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| e0fa01415d1f2f57b4846fc55678028e2a16f4eacfcd161b7e59424b2bd82f2a | primary-rfc9114 / pdf-page-32 | 1448:1821 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| e41ecf9ead327e7772198fd3f9bcbd1e2583783b50244ea6330f072dd82e7fea | primary-mqtt5 / pdf-page-96 | 827:1450 | b01b224d-5d2b-4fff-a03e-7c34aa597843 | 8 | BLOCKED_INDEX_MEMBERSHIP |
| e52561d0a64c22ee65a4e6de13e2995ed2438f61619b4de4948dda6a8499eccd | primary-rfc9114 / pdf-page-12 | 831:1124 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| e552b846410c3fcd42ba99c38aca8b978d66e2d298397f2afe5bc76e9df1879b | primary-rfc9111 / pdf-page-25 | 671:1036 | a7bc734a-abd7-4c79-8336-2b0dd6ae586a | 1 | VERIFIED |
| eab0a88a3eb2917f5b6bb7e75a67a5a38a5feec8932ca75c1e306229a9831296 | primary-rfc9001 / pdf-page-27 | 228:616 | 27c6a308-85be-4ea5-8e4b-075615439ae7 | 2 | VERIFIED |
| f103643775b1749455b6aa4b532c4349f19773d093675c12f2dfbc78b019c1a7 | primary-rfc9000 / pdf-page-49 | 798:1132 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| f1f5794bfb0982fd6ba06f1d1bd3cce357a90d944cb27d846bb05f748261a675 | primary-rfc9114 / pdf-page-17 | 1614:1956 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| f37deaa8048fe39bca1d9af177baececfebbfcaeab064b133242f5b5e0349e49 | primary-rfc9002 / pdf-page-13 | 765:893 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| f3feab19daa1f72859aa2d05e57155c478cc92b28e48a27a7d31cd2760d12b8e | primary-mqtt5 / pdf-page-103 | 3697:4176 | b01b224d-5d2b-4fff-a03e-7c34aa597843 | 4 | BLOCKED_INDEX_MEMBERSHIP |
| f831f17af0521a61a2d7da87cf0c8a4b6ae2310a7c4af78964dae06ace0dacfb | primary-rfc9000 / pdf-page-24 | 72:287 | b73e3423-9f26-4f1a-bcc1-b0fa68c52e09 | 1 | VERIFIED |
| f8a75e288e0fe68e523937ee3b560e59f22198aa5a7fa54b4ebf352d647c6c5b | primary-rfc9114 / pdf-page-29 | 693:889 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| fa417f908df455f55ecfe6798d70c47448bd461c869280ec04c9ae2eb8ae0fc2 | primary-rfc9114 / pdf-page-18 | 631:724 | b297aaf1-db50-43eb-8786-3e174077f2c3 | 1 | VERIFIED |
| fd720f9ec289b46f3e66a8146fa5371b6eee34d61cee01a473580ca376771ce0 | primary-mqtt5 / pdf-page-56 | 2273:2578 | b01b224d-5d2b-4fff-a03e-7c34aa597843 | 3 | BLOCKED_INDEX_MEMBERSHIP |
| fee9854c11d3b2a1f88fb9c4f5112e570670dd6da7c8e2f58377b1c141567b2b | primary-rfc9002 / pdf-page-15 | 73:472 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |
| ff7f81195392c6becfd7f38e28be8de919e494666d29f4284ed1223492e6bd72 | primary-rfc9002 / pdf-page-21 | 1625:2076 | 24272d7a-4c07-4d7d-960a-16e795625908 | 1 | VERIFIED |

## 案例支持组合

| Case | 映射 | Ranges | Groups | Aspects |
| --- | --- | --- | --- | --- |
| cw-primary-cache-auth-stale | FULL | 4 | 3 | 3 |
| cw-primary-cache-must-understand | FULL | 3 | 2 | 2 |
| cw-primary-cache-qualified-no-cache | FULL | 3 | 3 | 3 |
| cw-primary-h3-0rtt-settings | FULL | 4 | 3 | 3 |
| cw-primary-h3-connect-half-close | FULL | 5 | 4 | 4 |
| cw-primary-h3-content-length-exception | FULL | 3 | 2 | 2 |
| cw-primary-h3-control-stream | FULL | 4 | 4 | 4 |
| cw-primary-h3-early-response | FULL | 2 | 2 | 2 |
| cw-primary-h3-goaway-retry | FULL | 3 | 3 | 3 |
| cw-primary-h3-push-credit-safety | FULL | 4 | 2 | 2 |
| cw-primary-h3-settings-unknown-reserved | FULL | 3 | 3 | 3 |
| cw-primary-mqtt-expiry-separation | NONE | 0 | 0 | 0 |
| cw-primary-mqtt-qos2-transaction-boundary | NONE | 0 | 0 | 0 |
| cw-primary-mqtt-receive-quota | NONE | 0 | 0 | 0 |
| cw-primary-quic-0rtt-replay-business | FULL | 4 | 3 | 3 |
| cw-primary-quic-amplification-pto | FULL | 4 | 3 | 3 |
| cw-primary-quic-final-size | FULL | 3 | 3 | 3 |
| cw-primary-quic-key-discard-recovery | FULL | 2 | 2 | 2 |
| cw-primary-quic-latency-guarantee | FULL | 3 | 3 | 3 |
| cw-primary-quic-migration-confirmation | FULL | 4 | 3 | 3 |
| cw-primary-quic-path-validation | FULL | 5 | 3 | 3 |
| cw-primary-quic-persistent-congestion | FULL | 3 | 3 | 3 |
| cw-primary-quic-post-handshake-auth | FULL | 2 | 3 | 3 |
| cw-primary-quic-probe-window | FULL | 2 | 3 | 3 |
| cw-primary-quic-pto-calculation | FULL | 6 | 3 | 3 |
| cw-primary-quic-reset-directions | FULL | 3 | 3 | 3 |
| cw-primary-quic-rtt-sample | FULL | 4 | 3 | 3 |
| cw-primary-quic-stream-limit | FULL | 3 | 3 | 3 |
| cw-primary-quic-stream-order | FULL | 3 | 3 | 3 |
| cw-primary-tcp-effective-mss | FULL | 5 | 3 | 3 |
| cw-primary-tcp-simultaneous-open | FULL | 3 | 3 | 3 |
| cw-primary-tcp-version-source-identity | FULL | 3 | 3 | 3 |
| cw-primary-tcp-zero-window | FULL | 4 | 3 | 3 |
