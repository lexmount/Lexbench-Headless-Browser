# Five-engine L3 results

Run `l3_full_five_engine_v4`, 16,485 attempts.

## L3 frozen interactive environments

Unit: episode. k=3. Chrome must pass 3/3 on every bound driver; a miss is a task defect.
L3-a covers Apps, MiniWoB and WebShop. L3-b requires replay receipts, native steps and the terminal URL.
Incomplete triples, infrastructure faults and unavailable replay profiles are excluded. Performance is diagnostic.

| Lane | Engine | Observed 3/3 | Observed rate | Excluded triples | Scored 3/3 |
|---|---|---:|---:|---:|---:|
| L3-a | chrome | 719/719 | 100.00% | 0 | N/A |
| L3-a | moli | 469/718 | 65.32% | 1 | 469/718 |
| L3-a | lightpanda | 330/718 | 45.96% | 1 | 330/718 |
| L3-a | obscura | 182/716 | 25.42% | 3 | 182/716 |
| L3-a | kitesurf | 123/715 | 17.20% | 4 | 123/715 |
| L3-b | chrome | 380/380 | 100.00% | 0 | N/A |
| L3-b | moli | 264/380 | 69.47% | 0 | 264/380 |
| L3-b | lightpanda | 157/380 | 41.32% | 0 | 157/380 |
| L3-b | obscura | N/A | N/A | 380 | N/A |
| L3-b | kitesurf | N/A | N/A | 380 | N/A |

### Results by subset and driver

| subset | driver | engine | observed attempts passed | observed pass rate | observed episodes 3/3 | observed pass^3 | scored episodes | scored pass rate | scored pass^3 | infra / missing | oracle wall median ms | step median ms | attempt median ms | harness overhead median ms | peak PSS median MiB | memory curves | crash rate | reward divergences |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| l3.apps | agent_browser | chrome | 45/45 | 100.00% | 15/15 | 100.00% | 0 | — | — | 0 / 0 | 4441.5 | 147.9 | 5059.0 | 719.2 | 289.5 | 45 | 0.00% | 0 |
| l3.apps | agent_browser | moli | 45/45 | 100.00% | 15/15 | 100.00% | 15 | 100.00% | 100.00% | 0 / 0 | 5330.5 | 175.0 | 6003.0 | 744.3 | 44.8 | 45 | 0.00% | 0 |
| l3.apps | agent_browser | lightpanda | 35/45 | 77.78% | 11/15 | 73.33% | 15 | 77.78% | 73.33% | 0 / 0 | 3298.6 | 109.6 | 3951.0 | 721.1 | 25.5 | 45 | 0.00% | 0 |
| l3.apps | agent_browser | obscura | 3/42 | 7.14% | 1/14 | 7.14% | 14 | 7.14% | 7.14% | 3 / 0 | 10636.8 | 223.9 | 12765.0 | 2201.4 | 46.4 | 45 | 0.00% | 0 |
| l3.apps | agent_browser | kitesurf | 0/42 | 0.00% | 0/14 | 0.00% | 14 | 0.00% | 0.00% | 3 / 0 | 10019.5 | 10006.5 | 12472.0 | 2669.3 | 425.2 | 45 | 0.00% | 0 |
| l3.apps | cdp_use | chrome | 198/198 | 100.00% | 66/66 | 100.00% | 0 | — | — | 0 / 0 | 3699.3 | 105.9 | 4868.0 | 1088.6 | 305.9 | 198 | 0.00% | 0 |
| l3.apps | cdp_use | moli | 12/195 | 6.15% | 4/65 | 6.15% | 65 | 6.15% | 6.15% | 3 / 0 | 11502.3 | 123.3 | 14215.0 | 2589.4 | 40.6 | 198 | 0.00% | 0 |
| l3.apps | cdp_use | lightpanda | 0/195 | 0.00% | 0/65 | 0.00% | 65 | 0.00% | 0.00% | 3 / 0 | 143.1 | 35.7 | 2763.0 | 2597.5 | 16.4 | 198 | 0.00% | 0 |
| l3.apps | cdp_use | obscura | 3/195 | 1.54% | 1/65 | 1.54% | 65 | 1.54% | 1.54% | 3 / 0 | 10475.2 | 163.6 | 13065.0 | 2618.2 | 31.5 | 198 | 0.00% | 0 |
| l3.apps | cdp_use | kitesurf | 6/195 | 3.08% | 2/65 | 3.08% | 65 | 3.08% | 3.08% | 3 / 0 | 12191.0 | 130.1 | 14778.0 | 2589.2 | 558.3 | 198 | 0.00% | 0 |
| l3.apps | playwright | chrome | 228/228 | 100.00% | 76/76 | 100.00% | 0 | — | — | 0 / 0 | 6833.6 | 219.6 | 8332.0 | 1537.4 | 310.1 | 228 | 0.00% | 0 |
| l3.apps | playwright | moli | 167/228 | 73.25% | 38/76 | 50.00% | 76 | 73.25% | 50.00% | 0 / 0 | 11960.9 | 417.9 | 13756.0 | 1563.9 | 51.8 | 228 | 0.00% | 0 |
| l3.apps | playwright | lightpanda | 9/228 | 3.95% | 3/76 | 3.95% | 76 | 3.95% | 3.95% | 0 / 0 | 11166.3 | 167.4 | 14091.5 | 2891.6 | 31.4 | 228 | 0.00% | 0 |
| l3.apps | playwright | obscura | 6/228 | 2.63% | 2/76 | 2.63% | 76 | 2.63% | 2.63% | 0 / 0 | 11267.6 | 599.8 | 14117.0 | 2847.9 | 43.9 | 228 | 0.00% | 0 |
| l3.apps | playwright | kitesurf | 9/225 | 4.00% | 3/75 | 4.00% | 75 | 4.00% | 4.00% | 3 / 0 | 10778.8 | 10025.0 | 13714.5 | 2954.9 | 556.8 | 228 | 0.00% | 0 |
| l3.apps | chrome_devtools_mcp | chrome | 18/18 | 100.00% | 6/6 | 100.00% | 0 | — | — | 0 / 0 | 4303.4 | 689.2 | 6917.0 | 2668.4 | 283.4 | 18 | 0.00% | 0 |
| l3.apps | chrome_devtools_mcp | moli | 12/18 | 66.67% | 4/6 | 66.67% | 6 | 66.67% | 66.67% | 0 / 0 | 4818.5 | 693.8 | 7401.0 | 2888.2 | 50.1 | 18 | 0.00% | 0 |
| l3.apps | chrome_devtools_mcp | lightpanda | 6/18 | 33.33% | 2/6 | 33.33% | 6 | 33.33% | 33.33% | 0 / 0 | 6492.6 | 680.1 | 10630.5 | 4143.5 | 17.9 | 18 | 0.00% | 0 |
| l3.apps | chrome_devtools_mcp | obscura | 3/15 | 20.00% | 1/5 | 20.00% | 5 | 20.00% | 20.00% | 3 / 0 | 8116.4 | 686.0 | 12480.5 | 4420.7 | 26.2 | 18 | 0.00% | 0 |
| l3.apps | chrome_devtools_mcp | kitesurf | 6/15 | 40.00% | 2/5 | 40.00% | 5 | 40.00% | 40.00% | 3 / 0 | 9175.2 | 704.2 | 14266.5 | 4751.4 | 436.5 | 18 | 0.00% | 0 |
| l3.miniwob | agent_browser | chrome | 264/264 | 100.00% | 88/88 | 100.00% | 0 | — | — | 0 / 0 | 1174.1 | 163.1 | 2114.5 | 928.9 | 273.6 | 264 | 0.00% | 0 |
| l3.miniwob | agent_browser | moli | 192/264 | 72.73% | 64/88 | 72.73% | 88 | 72.73% | 72.73% | 0 / 0 | 1557.9 | 205.8 | 2664.5 | 1135.9 | 49.7 | 264 | 0.00% | 6 |
| l3.miniwob | agent_browser | lightpanda | 213/264 | 80.68% | 71/88 | 80.68% | 88 | 80.68% | 80.68% | 0 / 0 | 836.5 | 122.8 | 1839.0 | 1012.9 | 25.1 | 264 | 0.00% | 0 |
| l3.miniwob | agent_browser | obscura | 93/264 | 35.23% | 31/88 | 35.23% | 88 | 35.23% | 35.23% | 0 / 0 | 8751.6 | 232.8 | 10694.5 | 2242.1 | 49.6 | 264 | 0.00% | 0 |
| l3.miniwob | agent_browser | kitesurf | 0/264 | 0.00% | 0/88 | 0.00% | 88 | 0.00% | 0.00% | 0 / 0 | 8022.2 | 8008.2 | 11019.5 | 2996.7 | 423.7 | 264 | 0.00% | 0 |
| l3.miniwob | cdp_use | chrome | 264/264 | 100.00% | 88/88 | 100.00% | 0 | — | — | 0 / 0 | 967.3 | 116.1 | 2459.0 | 1452.7 | 271.7 | 264 | 0.00% | 0 |
| l3.miniwob | cdp_use | moli | 183/264 | 69.32% | 61/88 | 69.32% | 88 | 69.32% | 69.32% | 0 / 0 | 1298.1 | 138.4 | 2941.5 | 1656.0 | 46.3 | 264 | 0.00% | 6 |
| l3.miniwob | cdp_use | lightpanda | 0/264 | 0.00% | 0/88 | 0.00% | 88 | 0.00% | 0.00% | 0 / 0 | 177.6 | 22.2 | 3108.5 | 2914.7 | 18.9 | 264 | 0.00% | 0 |
| l3.miniwob | cdp_use | obscura | 117/264 | 44.32% | 39/88 | 44.32% | 88 | 44.32% | 44.32% | 0 / 0 | 8714.1 | 163.6 | 11171.5 | 2678.7 | 43.2 | 264 | 0.00% | 0 |
| l3.miniwob | cdp_use | kitesurf | 198/264 | 75.00% | 66/88 | 75.00% | 88 | 75.00% | 75.00% | 0 / 0 | 2743.6 | 180.5 | 4293.5 | 1576.1 | 516.4 | 264 | 0.00% | 0 |
| l3.miniwob | chrome_devtools_mcp | chrome | 270/270 | 100.00% | 90/90 | 100.00% | 0 | — | — | 0 / 0 | 4314.0 | 732.6 | 7349.5 | 2893.2 | 290.8 | 270 | 0.00% | 0 |
| l3.miniwob | chrome_devtools_mcp | moli | 191/270 | 70.74% | 63/90 | 70.00% | 90 | 70.74% | 70.00% | 0 / 0 | 5029.1 | 771.5 | 7918.5 | 3182.3 | 55.1 | 270 | 0.00% | 6 |
| l3.miniwob | chrome_devtools_mcp | lightpanda | 216/270 | 80.00% | 72/90 | 80.00% | 90 | 80.00% | 80.00% | 0 / 0 | 11277.4 | 719.3 | 14803.0 | 3158.8 | 31.8 | 270 | 0.00% | 0 |
| l3.miniwob | chrome_devtools_mcp | obscura | 0/270 | 0.00% | 0/90 | 0.00% | 90 | 0.00% | 0.00% | 0 / 0 | 8450.1 | 8000.8 | 13081.0 | 4607.5 | 37.6 | 270 | 0.00% | 0 |
| l3.miniwob | chrome_devtools_mcp | kitesurf | 0/270 | 0.00% | 0/90 | 0.00% | 90 | 0.00% | 0.00% | 0 / 0 | 7082.9 | 5547.4 | 12372.0 | 5242.2 | 435.0 | 270 | 0.00% | 0 |
| l3.miniwob | playwright | chrome | 270/270 | 100.00% | 90/90 | 100.00% | 0 | — | — | 0 / 0 | 1827.1 | 262.2 | 3660.0 | 1814.2 | 280.8 | 270 | 0.00% | 0 |
| l3.miniwob | playwright | moli | 198/270 | 73.33% | 66/90 | 73.33% | 90 | 73.33% | 73.33% | 0 / 0 | 3128.3 | 529.5 | 5144.5 | 1987.8 | 58.5 | 270 | 0.00% | 6 |
| l3.miniwob | playwright | lightpanda | 216/270 | 80.00% | 72/90 | 80.00% | 90 | 80.00% | 80.00% | 0 / 0 | 1312.9 | 183.1 | 3190.5 | 1867.7 | 32.3 | 270 | 0.00% | 0 |
| l3.miniwob | playwright | obscura | 171/270 | 63.33% | 57/90 | 63.33% | 90 | 63.33% | 63.33% | 0 / 0 | 3397.1 | 459.0 | 5270.0 | 2055.9 | 45.6 | 270 | 0.00% | 0 |
| l3.miniwob | playwright | kitesurf | 0/270 | 0.00% | 0/90 | 0.00% | 90 | 0.00% | 0.00% | 0 / 0 | 9019.0 | 8030.1 | 12359.5 | 3318.3 | 410.3 | 270 | 0.00% | 0 |
| l3.real_replay | agent_browser | chrome | 285/285 | 100.00% | 95/95 | 100.00% | 0 | — | — | 0 / 0 | 1775.8 | 499.4 | 3269.0 | 1404.9 | 316.1 | 285 | 0.00% | 0 |
| l3.real_replay | agent_browser | moli | 227/285 | 79.65% | 75/95 | 78.95% | 95 | 79.65% | 78.95% | 0 / 0 | 4501.2 | 897.5 | 6009.0 | 1530.2 | 62.0 | 285 | 1.05% | 0 |
| l3.real_replay | agent_browser | lightpanda | 156/285 | 54.74% | 52/95 | 54.74% | 95 | 54.74% | 54.74% | 0 / 0 | 3092.6 | 361.0 | 4232.0 | 1741.5 | 24.7 | 285 | 0.00% | 0 |
| l3.real_replay | agent_browser | obscura | 0/0 | — | 0/0 | — | 0 | — | — | 0 / 0 | — | — | 44.0 | — | 13.8 | 285 | 0.00% | 0 |
| l3.real_replay | agent_browser | kitesurf | 0/0 | — | 0/0 | — | 0 | — | — | 0 / 0 | — | — | 45.0 | — | 362.7 | 285 | 0.00% | 0 |
| l3.real_replay | cdp_use | chrome | 285/285 | 100.00% | 95/95 | 100.00% | 0 | — | — | 0 / 0 | 1666.6 | 314.9 | 3779.0 | 2002.6 | 298.4 | 285 | 0.00% | 0 |
| l3.real_replay | cdp_use | moli | 160/285 | 56.14% | 52/95 | 54.74% | 95 | 56.14% | 54.74% | 0 / 0 | 5259.0 | 409.6 | 7390.0 | 2435.7 | 57.5 | 285 | 1.05% | 0 |
| l3.real_replay | cdp_use | lightpanda | 6/285 | 2.11% | 2/95 | 2.11% | 95 | 2.11% | 2.11% | 0 / 0 | 414.8 | 122.9 | 3861.0 | 3390.9 | 15.8 | 285 | 0.00% | 0 |
| l3.real_replay | cdp_use | obscura | 0/0 | — | 0/0 | — | 0 | — | — | 0 / 0 | — | — | 44.0 | — | 13.6 | 285 | 0.00% | 0 |
| l3.real_replay | cdp_use | kitesurf | 0/0 | — | 0/0 | — | 0 | — | — | 0 / 0 | — | — | 44.0 | — | 362.2 | 285 | 0.00% | 0 |
| l3.real_replay | chrome_devtools_mcp | chrome | 285/285 | 100.00% | 95/95 | 100.00% | 0 | — | — | 0 / 0 | 3199.4 | 926.3 | 6826.0 | 3460.5 | 334.3 | 285 | 0.00% | 0 |
| l3.real_replay | chrome_devtools_mcp | moli | 222/285 | 77.89% | 74/95 | 77.89% | 95 | 77.89% | 77.89% | 0 / 0 | 5073.5 | 870.8 | 8583.0 | 3558.1 | 66.0 | 285 | 1.05% | 0 |
| l3.real_replay | chrome_devtools_mcp | lightpanda | 141/285 | 49.47% | 47/95 | 49.47% | 95 | 49.47% | 49.47% | 0 / 0 | 7031.1 | 896.8 | 11631.0 | 4386.6 | 24.8 | 285 | 0.00% | 0 |
| l3.real_replay | chrome_devtools_mcp | obscura | 0/0 | — | 0/0 | — | 0 | — | — | 0 / 0 | — | — | 43.0 | — | 13.8 | 285 | 0.00% | 0 |
| l3.real_replay | chrome_devtools_mcp | kitesurf | 0/0 | — | 0/0 | — | 0 | — | — | 0 / 0 | — | — | 45.0 | — | 361.9 | 285 | 0.00% | 0 |
| l3.real_replay | playwright | chrome | 285/285 | 100.00% | 95/95 | 100.00% | 0 | — | — | 0 / 0 | 2682.7 | 762.0 | 5119.0 | 2341.8 | 314.7 | 285 | 0.00% | 0 |
| l3.real_replay | playwright | moli | 191/285 | 67.02% | 63/95 | 66.32% | 95 | 67.02% | 66.32% | 0 / 0 | 8758.6 | 2078.8 | 11051.0 | 2518.7 | 75.0 | 285 | 1.05% | 0 |
| l3.real_replay | playwright | lightpanda | 168/285 | 58.95% | 56/95 | 58.95% | 95 | 58.95% | 58.95% | 0 / 0 | 5218.1 | 618.3 | 7285.0 | 2521.7 | 48.3 | 285 | 0.00% | 0 |
| l3.real_replay | playwright | obscura | 0/0 | — | 0/0 | — | 0 | — | — | 0 / 0 | — | — | 43.0 | — | 13.0 | 285 | 0.00% | 0 |
| l3.real_replay | playwright | kitesurf | 0/0 | — | 0/0 | — | 0 | — | — | 0 / 0 | — | — | 45.0 | — | 360.0 | 285 | 0.00% | 0 |
| l3.webshop | agent_browser | chrome | 150/150 | 100.00% | 50/50 | 100.00% | 0 | — | — | 0 / 0 | 8927.5 | 294.6 | 9543.0 | 563.2 | 300.9 | 150 | 0.00% | 0 |
| l3.webshop | agent_browser | moli | 150/150 | 100.00% | 50/50 | 100.00% | 50 | 100.00% | 100.00% | 0 / 0 | 9940.4 | 342.0 | 10534.0 | 620.4 | 54.0 | 150 | 0.00% | 0 |
| l3.webshop | agent_browser | lightpanda | 150/150 | 100.00% | 50/50 | 100.00% | 50 | 100.00% | 100.00% | 0 / 0 | 5116.0 | 167.8 | 5838.0 | 623.5 | 21.8 | 150 | 0.00% | 0 |
| l3.webshop | agent_browser | obscura | 0/150 | 0.00% | 0/50 | 0.00% | 50 | 0.00% | 0.00% | 0 / 0 | 8229.7 | 4125.9 | 10381.0 | 2119.6 | 43.0 | 150 | 0.00% | 0 |
| l3.webshop | agent_browser | kitesurf | 0/150 | 0.00% | 0/50 | 0.00% | 50 | 0.00% | 0.00% | 0 / 0 | 8023.6 | 8008.4 | 10506.5 | 2479.7 | 422.8 | 150 | 0.00% | 0 |
| l3.webshop | cdp_use | chrome | 150/150 | 100.00% | 50/50 | 100.00% | 0 | — | — | 0 / 0 | 6950.1 | 224.9 | 8200.5 | 1251.5 | 296.7 | 150 | 0.00% | 0 |
| l3.webshop | cdp_use | moli | 12/150 | 8.00% | 4/50 | 8.00% | 50 | 8.00% | 8.00% | 0 / 0 | 9796.8 | 240.5 | 12325.5 | 2584.8 | 38.9 | 150 | 0.00% | 0 |
| l3.webshop | cdp_use | lightpanda | 0/150 | 0.00% | 0/50 | 0.00% | 50 | 0.00% | 0.00% | 0 / 0 | 36.0 | 11.8 | 2556.0 | 2519.6 | 13.7 | 150 | 0.00% | 0 |
| l3.webshop | cdp_use | obscura | 0/150 | 0.00% | 0/50 | 0.00% | 50 | 0.00% | 0.00% | 0 / 0 | 8165.2 | 4172.0 | 10685.5 | 2508.8 | 30.2 | 150 | 0.00% | 0 |
| l3.webshop | cdp_use | kitesurf | 0/150 | 0.00% | 0/50 | 0.00% | 50 | 0.00% | 0.00% | 0 / 0 | 11862.9 | 643.2 | 14477.5 | 2582.1 | 493.2 | 150 | 0.00% | 0 |
| l3.webshop | chrome_devtools_mcp | chrome | 150/150 | 100.00% | 50/50 | 100.00% | 0 | — | — | 0 / 0 | 33776.7 | 1242.4 | 36620.0 | 2563.1 | 301.0 | 150 | 0.00% | 0 |
| l3.webshop | chrome_devtools_mcp | moli | 150/150 | 100.00% | 50/50 | 100.00% | 50 | 100.00% | 100.00% | 0 / 0 | 24769.6 | 799.4 | 27337.5 | 2500.9 | 53.5 | 150 | 0.00% | 0 |
| l3.webshop | chrome_devtools_mcp | lightpanda | 0/150 | 0.00% | 0/50 | 0.00% | 50 | 0.00% | 0.00% | 0 / 0 | 8886.9 | 4430.7 | 13031.5 | 4109.8 | 21.6 | 150 | 0.00% | 0 |
| l3.webshop | chrome_devtools_mcp | obscura | 0/150 | 0.00% | 0/50 | 0.00% | 50 | 0.00% | 0.00% | 0 / 0 | 8970.9 | 4817.1 | 13301.5 | 4311.0 | 34.6 | 150 | 0.00% | 0 |
| l3.webshop | chrome_devtools_mcp | kitesurf | 0/150 | 0.00% | 0/50 | 0.00% | 50 | 0.00% | 0.00% | 0 / 0 | 9981.1 | 4528.9 | 14950.0 | 4970.5 | 494.3 | 150 | 0.00% | 0 |
| l3.webshop | playwright | chrome | 150/150 | 100.00% | 50/50 | 100.00% | 0 | — | — | 0 / 0 | 13001.2 | 425.3 | 14626.0 | 1627.4 | 315.1 | 150 | 0.00% | 0 |
| l3.webshop | playwright | moli | 150/150 | 100.00% | 50/50 | 100.00% | 50 | 100.00% | 100.00% | 0 / 0 | 21116.5 | 732.4 | 22950.0 | 1567.0 | 65.3 | 150 | 0.00% | 0 |
| l3.webshop | playwright | lightpanda | 147/150 | 98.00% | 49/50 | 98.00% | 50 | 98.00% | 98.00% | 0 / 0 | 8947.9 | 300.0 | 10404.0 | 1444.0 | 33.2 | 150 | 0.00% | 0 |
| l3.webshop | playwright | obscura | 150/150 | 100.00% | 50/50 | 100.00% | 50 | 100.00% | 100.00% | 0 / 0 | 16464.7 | 572.3 | 17940.0 | 1334.3 | 44.2 | 150 | 0.00% | 0 |
| l3.webshop | playwright | kitesurf | 150/150 | 100.00% | 50/50 | 100.00% | 50 | 100.00% | 100.00% | 0 / 0 | 48138.9 | 1705.9 | 49624.0 | 1401.6 | 569.0 | 150 | 0.00% | 0 |

Oracle wall time covers native navigation and DSL execution. Attempt time also includes adapter/binding/grading work.
Memory curves and peak PSS are unscored, concurrent diagnostics; no calibrated resource comparison is claimed.

### L3 failure class and origin

| subset | engine | driver | failure class | origin | attempts |
|---|---|---|---|---|---:|
| l3.apps | lightpanda | agent_browser | cdp_semantic | l3_oracle | 1 |
| l3.apps | lightpanda | agent_browser | timeout | l3_oracle | 9 |
| l3.apps | obscura | agent_browser | infra | l3_navigate | 3 |
| l3.apps | obscura | agent_browser | timeout | l3_oracle | 39 |
| l3.apps | kitesurf | agent_browser | cdp_semantic | l3_oracle | 3 |
| l3.apps | kitesurf | agent_browser | infra | l3_navigate | 3 |
| l3.apps | kitesurf | agent_browser | timeout | l3_oracle | 39 |
| l3.apps | moli | cdp_use | infra | l3_navigate | 3 |
| l3.apps | moli | cdp_use | timeout | l3_oracle | 183 |
| l3.apps | lightpanda | cdp_use | engine_unsupported | l3_oracle | 189 |
| l3.apps | lightpanda | cdp_use | infra | l3_navigate | 3 |
| l3.apps | lightpanda | cdp_use | timeout | l3_oracle | 6 |
| l3.apps | obscura | cdp_use | infra | l3_navigate | 3 |
| l3.apps | obscura | cdp_use | timeout | l3_oracle | 192 |
| l3.apps | kitesurf | cdp_use | infra | l3_navigate | 3 |
| l3.apps | kitesurf | cdp_use | timeout | l3_oracle | 189 |
| l3.apps | moli | playwright | cdp_semantic | l3_oracle | 61 |
| l3.apps | lightpanda | playwright | timeout | l3_oracle | 219 |
| l3.apps | obscura | playwright | timeout | l3_oracle | 222 |
| l3.apps | kitesurf | playwright | infra | l3_navigate | 3 |
| l3.apps | kitesurf | playwright | timeout | l3_oracle | 216 |
| l3.apps | moli | chrome_devtools_mcp | cdp_semantic | l3_oracle | 3 |
| l3.apps | moli | chrome_devtools_mcp | timeout | l3_oracle | 3 |
| l3.apps | lightpanda | chrome_devtools_mcp | cdp_semantic | l3_oracle | 3 |
| l3.apps | lightpanda | chrome_devtools_mcp | timeout | l3_oracle | 9 |
| l3.apps | obscura | chrome_devtools_mcp | cdp_semantic | l3_oracle | 3 |
| l3.apps | obscura | chrome_devtools_mcp | infra | l3_navigate | 3 |
| l3.apps | obscura | chrome_devtools_mcp | timeout | l3_oracle | 9 |
| l3.apps | kitesurf | chrome_devtools_mcp | infra | l3_navigate | 3 |
| l3.apps | kitesurf | chrome_devtools_mcp | timeout | l3_oracle | 9 |
| l3.miniwob | moli | agent_browser | timeout | l3_oracle | 72 |
| l3.miniwob | lightpanda | agent_browser | cdp_semantic | l3_state | 6 |
| l3.miniwob | lightpanda | agent_browser | timeout | l3_oracle | 45 |
| l3.miniwob | obscura | agent_browser | cdp_semantic | l3_oracle | 48 |
| l3.miniwob | obscura | agent_browser | timeout | l3_oracle | 123 |
| l3.miniwob | kitesurf | agent_browser | timeout | l3_oracle | 264 |
| l3.miniwob | moli | cdp_use | timeout | l3_oracle | 81 |
| l3.miniwob | lightpanda | cdp_use | engine_unsupported | l3_oracle | 264 |
| l3.miniwob | obscura | cdp_use | timeout | l3_oracle | 147 |
| l3.miniwob | kitesurf | cdp_use | timeout | l3_oracle | 66 |
| l3.miniwob | moli | chrome_devtools_mcp | timeout | l3_oracle | 79 |
| l3.miniwob | lightpanda | chrome_devtools_mcp | timeout | l3_oracle | 54 |
| l3.miniwob | obscura | chrome_devtools_mcp | timeout | l3_oracle | 270 |
| l3.miniwob | kitesurf | chrome_devtools_mcp | timeout | l3_oracle | 270 |
| l3.miniwob | moli | playwright | timeout | l3_oracle | 72 |
| l3.miniwob | lightpanda | playwright | timeout | l3_oracle | 54 |
| l3.miniwob | obscura | playwright | timeout | l3_oracle | 99 |
| l3.miniwob | kitesurf | playwright | timeout | l3_oracle | 270 |
| l3.real_replay | moli | agent_browser | cdp_semantic | l3_state | 3 |
| l3.real_replay | moli | agent_browser | infra | engine_process | 3 |
| l3.real_replay | moli | agent_browser | timeout | l3_oracle | 52 |
| l3.real_replay | lightpanda | agent_browser | cdp_semantic | l3_oracle | 6 |
| l3.real_replay | lightpanda | agent_browser | timeout | l3_oracle | 123 |
| l3.real_replay | obscura | agent_browser | engine_unsupported | l3_replay_transport | 285 |
| l3.real_replay | kitesurf | agent_browser | engine_unsupported | l3_replay_transport | 285 |
| l3.real_replay | moli | cdp_use | cdp_semantic | l3_oracle | 12 |
| l3.real_replay | moli | cdp_use | infra | engine_process | 3 |
| l3.real_replay | moli | cdp_use | timeout | l3_navigate | 3 |
| l3.real_replay | moli | cdp_use | timeout | l3_oracle | 107 |
| l3.real_replay | lightpanda | cdp_use | cdp_semantic | l3_oracle | 3 |
| l3.real_replay | lightpanda | cdp_use | engine_unsupported | l3_oracle | 254 |
| l3.real_replay | lightpanda | cdp_use | timeout | l3_oracle | 22 |
| l3.real_replay | obscura | cdp_use | engine_unsupported | l3_replay_transport | 285 |
| l3.real_replay | kitesurf | cdp_use | engine_unsupported | l3_replay_transport | 285 |
| l3.real_replay | moli | chrome_devtools_mcp | cdp_semantic | l3_oracle | 6 |
| l3.real_replay | moli | chrome_devtools_mcp | infra | engine_process | 3 |
| l3.real_replay | moli | chrome_devtools_mcp | timeout | l3_navigate | 3 |
| l3.real_replay | moli | chrome_devtools_mcp | timeout | l3_oracle | 51 |
| l3.real_replay | lightpanda | chrome_devtools_mcp | cdp_semantic | l3_oracle | 3 |
| l3.real_replay | lightpanda | chrome_devtools_mcp | timeout | l3_oracle | 141 |
| l3.real_replay | obscura | chrome_devtools_mcp | engine_unsupported | l3_replay_transport | 285 |
| l3.real_replay | kitesurf | chrome_devtools_mcp | engine_unsupported | l3_replay_transport | 285 |
| l3.real_replay | moli | playwright | infra | engine_process | 3 |
| l3.real_replay | moli | playwright | timeout | l3_oracle | 91 |
| l3.real_replay | lightpanda | playwright | cdp_semantic | l3_oracle | 3 |
| l3.real_replay | lightpanda | playwright | timeout | l3_oracle | 114 |
| l3.real_replay | obscura | playwright | engine_unsupported | l3_replay_transport | 285 |
| l3.real_replay | kitesurf | playwright | engine_unsupported | l3_replay_transport | 285 |
| l3.webshop | obscura | agent_browser | timeout | l3_oracle | 150 |
| l3.webshop | kitesurf | agent_browser | timeout | l3_oracle | 150 |
| l3.webshop | moli | cdp_use | timeout | l3_oracle | 138 |
| l3.webshop | lightpanda | cdp_use | engine_unsupported | l3_oracle | 150 |
| l3.webshop | obscura | cdp_use | timeout | l3_oracle | 150 |
| l3.webshop | kitesurf | cdp_use | timeout | l3_oracle | 150 |
| l3.webshop | lightpanda | chrome_devtools_mcp | timeout | l3_oracle | 150 |
| l3.webshop | obscura | chrome_devtools_mcp | timeout | l3_oracle | 150 |
| l3.webshop | kitesurf | chrome_devtools_mcp | timeout | l3_oracle | 150 |
| l3.webshop | lightpanda | playwright | timeout | l3_oracle | 3 |

### L3 Chrome qualification

- `apps_calendar_meeting_01`: pass
- `apps_calendar_meeting_02`: pass
- `apps_calendar_meeting_03`: pass
- `apps_calendar_meeting_04`: pass
- `apps_calendar_meeting_05`: pass
- `apps_calendar_reschedule_01`: pass
- `apps_calendar_reschedule_02`: pass
- `apps_calendar_reschedule_03`: pass
- `apps_calendar_reschedule_04`: pass
- `apps_calendar_reschedule_05`: pass
- `apps_core_controls`: pass
- `apps_core_frames`: pass
- `apps_core_isolation_a`: pass
- `apps_core_isolation_b`: pass
- `apps_core_virtual_list`: pass
- `apps_demo_checkout`: pass
- `apps_forum_moderate_01`: pass
- `apps_forum_moderate_02`: pass
- `apps_forum_moderate_03`: pass
- `apps_forum_moderate_04`: pass
- `apps_forum_moderate_05`: pass
- `apps_forum_publish_01`: pass
- `apps_forum_publish_02`: pass
- `apps_forum_publish_03`: pass
- `apps_forum_publish_04`: pass
- `apps_forum_publish_05`: pass
- `apps_helpdesk_escalate_01`: pass
- `apps_helpdesk_escalate_02`: pass
- `apps_helpdesk_escalate_03`: pass
- `apps_helpdesk_escalate_04`: pass
- `apps_helpdesk_escalate_05`: pass
- `apps_helpdesk_resolve_01`: pass
- `apps_helpdesk_resolve_02`: pass
- `apps_helpdesk_resolve_03`: pass
- `apps_helpdesk_resolve_04`: pass
- `apps_helpdesk_resolve_05`: pass
- `apps_inventory_markdown_01`: pass
- `apps_inventory_markdown_02`: pass
- `apps_inventory_markdown_03`: pass
- `apps_inventory_markdown_04`: pass
- `apps_inventory_markdown_05`: pass
- `apps_inventory_restock_01`: pass
- `apps_inventory_restock_02`: pass
- `apps_inventory_restock_03`: pass
- `apps_inventory_restock_04`: pass
- `apps_inventory_restock_05`: pass
- `apps_mail_compose_01`: pass
- `apps_mail_compose_02`: pass
- `apps_mail_compose_03`: pass
- `apps_mail_compose_04`: pass
- `apps_mail_compose_05`: pass
- `apps_mail_reply_01`: pass
- `apps_mail_reply_02`: pass
- `apps_mail_reply_03`: pass
- `apps_mail_reply_04`: pass
- `apps_mail_reply_05`: pass
- `apps_shop_purchase_01`: pass
- `apps_shop_purchase_02`: pass
- `apps_shop_purchase_03`: pass
- `apps_shop_purchase_04`: pass
- `apps_shop_purchase_05`: pass
- `apps_shop_revise_01`: pass
- `apps_shop_revise_02`: pass
- `apps_shop_revise_03`: pass
- `apps_shop_revise_04`: pass
- `apps_shop_revise_05`: pass
- `apps_travel_change_01`: pass
- `apps_travel_change_02`: pass
- `apps_travel_change_03`: pass
- `apps_travel_change_04`: pass
- `apps_travel_change_05`: pass
- `apps_travel_reserve_01`: pass
- `apps_travel_reserve_02`: pass
- `apps_travel_reserve_03`: pass
- `apps_travel_reserve_04`: pass
- `apps_travel_reserve_05`: pass
- `miniwob_book_flight_01`: pass
- `miniwob_book_flight_02`: pass
- `miniwob_book_flight_03`: pass
- `miniwob_book_flight_04`: pass
- `miniwob_book_flight_nodelay_01`: pass
- `miniwob_book_flight_nodelay_02`: pass
- `miniwob_book_flight_nodelay_03`: pass
- `miniwob_book_flight_nodelay_04`: pass
- `miniwob_choose_date_01`: pass
- `miniwob_choose_date_02`: pass
- `miniwob_choose_date_easy_01`: pass
- `miniwob_choose_date_easy_02`: pass
- `miniwob_choose_date_medium_01`: pass
- `miniwob_choose_date_medium_02`: pass
- `miniwob_choose_date_nodelay_01`: pass
- `miniwob_choose_date_nodelay_02`: pass
- `miniwob_click_tab_2_01`: pass
- `miniwob_click_tab_2_02`: pass
- `miniwob_click_tab_2_03`: pass
- `miniwob_click_tab_2_hard_01`: pass
- `miniwob_click_tab_2_hard_02`: pass
- `miniwob_click_tab_2_hard_03`: pass
- `miniwob_click_tab_2_hard_04`: pass
- `miniwob_click_tab_2_hard_05`: pass
- `miniwob_click_tab_2_hard_06`: pass
- `miniwob_click_tab_2_medium_01`: pass
- `miniwob_click_tab_2_medium_02`: pass
- `miniwob_click_tab_2_medium_03`: pass
- `miniwob_email_inbox_01`: pass
- `miniwob_email_inbox_02`: pass
- `miniwob_email_inbox_delete_01`: pass
- `miniwob_email_inbox_delete_02`: pass
- `miniwob_email_inbox_forward_01`: pass
- `miniwob_email_inbox_forward_02`: pass
- `miniwob_email_inbox_forward_nl_01`: pass
- `miniwob_email_inbox_forward_nl_02`: pass
- `miniwob_email_inbox_forward_nl_turk_01`: pass
- `miniwob_email_inbox_forward_nl_turk_02`: pass
- `miniwob_email_inbox_important_01`: pass
- `miniwob_email_inbox_important_02`: pass
- `miniwob_email_inbox_nl_turk_01`: pass
- `miniwob_email_inbox_nl_turk_02`: pass
- `miniwob_email_inbox_noscroll_01`: pass
- `miniwob_email_inbox_noscroll_02`: pass
- `miniwob_email_inbox_reply_01`: pass
- `miniwob_email_inbox_reply_02`: pass
- `miniwob_email_inbox_star_reply_01`: pass
- `miniwob_email_inbox_star_reply_02`: pass
- `miniwob_enter_date_01`: pass
- `miniwob_enter_date_02`: pass
- `miniwob_form_sequence_01`: pass
- `miniwob_form_sequence_02`: pass
- `miniwob_form_sequence_2_01`: pass
- `miniwob_form_sequence_2_02`: pass
- `miniwob_form_sequence_3_01`: pass
- `miniwob_form_sequence_3_02`: pass
- `miniwob_login_user_01`: pass
- `miniwob_login_user_02`: pass
- `miniwob_login_user_popup_01`: pass
- `miniwob_login_user_popup_02`: pass
- `miniwob_order_food_01`: pass
- `miniwob_order_food_02`: pass
- `miniwob_order_food_03`: pass
- `miniwob_order_food_04`: pass
- `miniwob_search_engine_01`: pass
- `miniwob_search_engine_02`: pass
- `miniwob_search_engine_03`: pass
- `miniwob_search_engine_04`: pass
- `miniwob_search_engine_05`: pass
- `miniwob_search_engine_06`: pass
- `miniwob_social_media_01`: pass
- `miniwob_social_media_02`: pass
- `miniwob_social_media_03`: pass
- `miniwob_social_media_04`: pass
- `miniwob_social_media_all_01`: pass
- `miniwob_social_media_all_02`: pass
- `miniwob_social_media_all_03`: pass
- `miniwob_social_media_all_04`: pass
- `miniwob_social_media_some_01`: pass
- `miniwob_social_media_some_02`: pass
- `miniwob_social_media_some_03`: pass
- `miniwob_social_media_some_04`: pass
- `miniwob_terminal_01`: pass
- `miniwob_terminal_02`: pass
- `miniwob_terminal_03`: pass
- `miniwob_terminal_04`: pass
- `miniwob_use_autocomplete_01`: pass
- `miniwob_use_autocomplete_02`: pass
- `miniwob_use_autocomplete_nodelay_01`: pass
- `miniwob_use_autocomplete_nodelay_02`: pass
- `rr_163_news_nav`: pass
- `rr_3dm_news_nav`: pass
- `rr_arxiv_listing_readonly`: pass
- `rr_books_category_art`: pass
- `rr_books_category_childrens`: pass
- `rr_books_category_classics`: pass
- `rr_books_category_fantasy`: pass
- `rr_books_category_fiction`: pass
- `rr_books_category_historical`: pass
- `rr_books_category_history`: pass
- `rr_books_category_music`: pass
- `rr_books_category_mystery`: pass
- `rr_books_category_new_adult`: pass
- `rr_books_category_nonfiction`: pass
- `rr_books_category_paranormal`: pass
- `rr_books_category_philosophy`: pass
- `rr_books_category_poetry`: pass
- `rr_books_category_religion`: pass
- `rr_books_category_romance`: pass
- `rr_books_category_science`: pass
- `rr_books_category_science_fiction`: pass
- `rr_books_category_sequential`: pass
- `rr_books_category_sports_and_games`: pass
- `rr_books_category_womens`: pass
- `rr_books_category_young_adult`: pass
- `rr_books_pagination`: pass
- `rr_books_product_detail`: pass
- `rr_books_travel_category`: pass
- `rr_cctv_nav`: pass
- `rr_gamersky_news_nav`: pass
- `rr_hf_dataset_imdb`: pass
- `rr_hf_dataset_wikipedia`: pass
- `rr_hf_model_gpt2`: pass
- `rr_hf_model_mpnet`: pass
- `rr_hn_ask_comments`: pass
- `rr_hn_newest_comments`: pass
- `rr_hn_newest_nav`: pass
- `rr_hn_past_comments`: pass
- `rr_hn_show_comments`: pass
- `rr_hn_top_story_comments`: pass
- `rr_pydocs_library`: pass
- `rr_pydocs_module_argparse`: pass
- `rr_pydocs_module_asyncio`: pass
- `rr_pydocs_module_collections`: pass
- `rr_pydocs_module_csv`: pass
- `rr_pydocs_module_datetime`: pass
- `rr_pydocs_module_functools`: pass
- `rr_pydocs_module_itertools`: pass
- `rr_pydocs_module_json`: pass
- `rr_pydocs_module_logging`: pass
- `rr_pydocs_module_pathlib`: pass
- `rr_pydocs_module_sqlite3`: pass
- `rr_pydocs_module_unittest`: pass
- `rr_pydocs_section_c_api`: pass
- `rr_pydocs_section_extending`: pass
- `rr_pydocs_section_faq`: pass
- `rr_pydocs_section_howto`: pass
- `rr_pydocs_section_installing`: pass
- `rr_pydocs_section_reference`: pass
- `rr_pydocs_section_tutorial`: pass
- `rr_pydocs_section_using`: pass
- `rr_pydocs_zh_faq`: pass
- `rr_pydocs_zh_howto`: pass
- `rr_pydocs_zh_library`: pass
- `rr_pydocs_zh_reference`: pass
- `rr_pydocs_zh_tutorial`: pass
- `rr_pydocs_zh_using`: pass
- `rr_quotes_author_bio`: pass
- `rr_quotes_author_filter`: pass
- `rr_quotes_love_tag`: pass
- `rr_quotes_pagination`: pass
- `rr_quotes_tag_author_books`: pass
- `rr_quotes_tag_author_friendship`: pass
- `rr_quotes_tag_author_humor`: pass
- `rr_quotes_tag_author_inspirational`: pass
- `rr_quotes_tag_author_life`: pass
- `rr_quotes_tag_author_reading`: pass
- `rr_quotes_tag_author_simile`: pass
- `rr_quotes_tag_author_truth`: pass
- `rr_quotes_tag_page_humor`: pass
- `rr_quotes_tag_page_inspirational`: pass
- `rr_quotes_tag_page_life`: pass
- `rr_quotes_tag_page_love`: pass
- `rr_sina_finance_nav`: pass
- `rr_wiki_algorithm`: pass
- `rr_wiki_artificial_intelligence`: pass
- `rr_wiki_bletchley_park`: pass
- `rr_wiki_computability_theory`: pass
- `rr_wiki_guido_van_rossum`: pass
- `rr_wiki_machine_learning`: pass
- `rr_wiki_neural_network_machine_learning`: pass
- `rr_wiki_programming_language`: pass
- `rr_wiki_turing_machine`: pass
- `rr_wikipedia_article_nav`: pass
- `rr_xinhua_nav`: pass
- `webshop_001`: pass
- `webshop_002`: pass
- `webshop_003`: pass
- `webshop_004`: pass
- `webshop_005`: pass
- `webshop_006`: pass
- `webshop_007`: pass
- `webshop_008`: pass
- `webshop_009`: pass
- `webshop_010`: pass
- `webshop_011`: pass
- `webshop_012`: pass
- `webshop_013`: pass
- `webshop_014`: pass
- `webshop_015`: pass
- `webshop_016`: pass
- `webshop_017`: pass
- `webshop_018`: pass
- `webshop_019`: pass
- `webshop_020`: pass
- `webshop_021`: pass
- `webshop_022`: pass
- `webshop_023`: pass
- `webshop_024`: pass
- `webshop_025`: pass
- `webshop_026`: pass
- `webshop_027`: pass
- `webshop_028`: pass
- `webshop_029`: pass
- `webshop_030`: pass
- `webshop_031`: pass
- `webshop_032`: pass
- `webshop_033`: pass
- `webshop_034`: pass
- `webshop_035`: pass
- `webshop_036`: pass
- `webshop_037`: pass
- `webshop_038`: pass
- `webshop_039`: pass
- `webshop_040`: pass
- `webshop_041`: pass
- `webshop_042`: pass
- `webshop_043`: pass
- `webshop_044`: pass
- `webshop_045`: pass
- `webshop_046`: pass
- `webshop_047`: pass
- `webshop_048`: pass
- `webshop_049`: pass
- `webshop_050`: pass
