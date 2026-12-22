# coordination：岗位交接

- 导演完成 brief、剧本、分镜与提示词锁定后，运行 tools/precheck_project.py，PASS 且 0 FAIL、0 WARN 后交给动画。
- 动画生成、拼接并自检，创建 READY 后交给审片。
- 审片六项均 ≥ 8 创建 PASSED；否则带时间点打回。
- 熔断：单轮返工最多 2–3 次自检重试，连续未过即停止并上报。
- 守卫：不擅自使用额外额度或按需额度。
