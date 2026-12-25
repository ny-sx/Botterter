# 金の値動きについて、世界の資料を集めて調べた結果（2026-12-25）

- 対話セッション。人間の依頼「強い戦略を考え出せるように調査。世界中から情報を取得、AI の研究の強みを活かす、既存の枠に囚われない」、計画は人間が承認。
- 読む係 7 体と疑う係 1 体で行った。読む係は言語・分野ごとに分担した（英語の論文、中国語、日本語・韓国語、ドイツ語・ロシア語・トルコ語など、インド・中東・東南アジア、銀行・取引所・指数会社、他市場・他分野・AI）。検索は約 280 回、開いたページは約 250。
- **数字は出典の記載のまま**で、要約用の小さなモデルを通して読んだものが多い。作り込む前に原文で確かめること。自動取得を断られたページと有料のデータは使っていない。
- ここから選んだ 12 案の測り方は `prereg_20261225.md`、結果は `hypotheses.md` と本ページの末尾。

## 結論
1. **費用込み・未使用期間つきで、金の向きを当てたと示した資料は、どの言語にも 1 つもなかった。** 数字は多いが、ほとんどが費用なし、同じ期間での後付け。
2. 現物の市場（インド、中国、トルコ、ベトナム、スイス、ロシア、韓国）は、世界価格の**後を追う**という検証がほとんど。
3. 複数の担当が別々に挙げたのは 3 つ。「アジア時間に上がり米国時間に弱い」（7 体中 6 体）、「金曜に上がる」（2 体）、「年末から 1 月に上がる」（4 体）。
4. AI に相場を直接当てさせる方法には、良い証拠がない。AI が役に立つのは、広く読むこと、測る前に条件を固定すること、多くの市場で同じ仕組みを確かめること。

## 主張の一覧
### 建玉（先物の投機筋の持ち高、CFTC の週次報告）
| 主張 | 数字 | 費用・未使用期間 | 出典 | 扱い |
|---|---|---|---|---|
| 投機筋が 1 週間に大きく買うと、その後 2 週間は安くなりやすい | 金を含む 26 商品、1994〜2014 年。翌週への傾き -4.04（t -5.99）。報告の公表後にあたる 5〜10 日目の差 0.30 %（t 3.62） | なし・同じ期間（前半後半とも有意） | [Kang ほか（Journal of Finance 2020 の草稿）](https://www7.uc.cl/economia/finance_uc/docs/conferences/11th/Rouwenhorst-Tale%20of%20two%20premiums.pdf) | 測らない。商品をまたぐ比較の効果で、本物でも金だけでは約 16 年で t 約 0.7 |
| 投機筋がすでに大きく買っている側へのブレイクは成績が良い | 47 市場、100 日の高値抜けの買いで PF 1.48 → 2.53（40 日では 1.09 → 約 1.3）。金だけの数字はなし | 不明 | [toushi-strategy.com](https://toushi-strategy.com/cot/trendfollow_cot/) | 3 番（20 日の抜けを 5 日持つ形にしたのは自分たちの案） |
| 建玉だけで金の売買時期を決める | シャープ 0.650、持ち続けると 0.658 | - | [GMO の技術ブログ](https://recruit.group.gmo/engineer/jisedai/blog/cftc_commodity_strategy/) | 否定的 |
### オプション・金利・ETF
| 主張 | 数字 | 費用・未使用期間 | 出典 | 扱い |
|---|---|---|---|---|
| 金のオプションが割高（GVZ が実際の値動きより大きい）なほど、翌月の金が高い | 2008-06〜2014-12、傾き 0.93（t 2.06）、決定係数 7.6 % | 費用なし・同じ期間 | [ブラジル中銀 WP 455](https://www.bcb.gov.br/pec/wps/ingl/wps455.pdf) | 4 番。別の 2 つの研究（[Hannover dp-616](http://diskussionspapiere.wiwi.uni-hannover.de/pdf_bib/dp-616.pdf)、[Prokopczuk / Wese Simen](https://www.efmaefm.org/0EFMAMEETINGS/EFMA%20ANNUAL%20MEETINGS/2013-Reading/papers/EFMA2013_0247_fullpaper.pdf)）も、割高さの定義をそろえると同じ向き |
| 米国の利上げ・利下げの驚きの後、長期金利は約 50 日かけて同じ向きに動く | 10bp の驚きで当日 1.7bp、50 日後 14bp | 売買の検証なし。金への当てはめは推測 | [NBER w25127](https://www.nber.org/papers/w25127) | 5 番（大きく動いた日すべてに広げた） |
| ETF に資金が大きく入ると、翌月は負けやすい | 月 1.1〜2.0 %（ETF 全般） | 金だけの検証なし | [Review of Finance 2021](https://ideas.repec.org/a/oup/revfin/v25y2021i4p937-972..html) | 6 番。元の研究は ETF どうしの比較で、金の中での時期の比較に当てはめたのは自分たちの案。金の ETF は「価格の後を追う」という資料が多い |
| 実質金利で金を予測する | 同じ日の関係だけ。2022 年以降は関係が崩れた | - | [シカゴ連銀](https://www.chicagofed.org/publications/chicago-fed-letter/2021/464)、[ECB](https://www.ecb.europa.eu/press/other-publications/ire/focus/html/ecb.irebox202506_01~f93400a4aa.en.html) | 否定的 |
| 指標の予想との差の後も、同じ向きに動き続ける | 反応の大半は 90 秒。雇用統計との相関は 1 時間後 -0.54、4 時間後 -0.43 と弱まる | - | [要旨](https://econpapers.repec.org/RePEc:eee:finana:v:41:y:2015:i:c:p:292-302)、[FXStreet](https://www.fxstreet.com/analysis/us-august-nonfarm-payrolls-preview-analyzing-gold-price-reaction-to-nfp-surprises-202509041000) | 測れない。手元の予想値が市場の予想ではなかった（下の「データの注意」）。金利の反応で見る 5 番が代わり |
### 時間帯・曜日・季節
| 主張 | 数字 | 費用・未使用期間 | 出典 | 扱い |
|---|---|---|---|---|
| アジア時間に上がり、米国時間に弱い | COMEX 2001〜2018 年: 夜 +18.6 %/年、昼の売り +10.0 %/年。2026 年上半期: アジア +12.97 %、米国 -15.08 %。年ごとの差が大きい（2021〜2026 年のアジア: +72、-60、+172、+262、+830、+1,853 ドル） | スプレッド全額を引くと 2013〜2018 年は消える | [CBS の修士論文](https://research-api.cbs.dk/ws/portalfiles/portal/59803241/651553_Thesis_Contract_13383.pdf)、[Blose ほか 2018](https://ideas.repec.org/a/spr/jecfin/v42y2018i3d10.1007_s12197-017-9403-0.html)、[Caixin（WGC）](https://www.caixinglobal.com/2026-07-03/analysis-gold-caught-in-a-tug-of-war-between-asian-bulls-and-a-hawkish-fed-102460438.html)、[evtradelabs](https://evtradelabs.com/blog/xauusd-seasonality-day-month-session)（業者） | 7 番（向きを固定せず、直近 60 日に合わせる）。固定の「夜だけ買い」は 2024 年以降で測定済み |
| 金曜に上がる | 2006〜2026 年 +0.138 %（t 3.80）、前半 +0.177 %・後半 +0.099 %。COMEX 2001〜2018 年は年率 +29 % | 費用なし。1995〜2020 年は持ち続けた場合に少し負けたという資料もある | evtradelabs、CBS、[seasonax](https://www.seasonax.com/the-strange-behavior-of-gold-investors-from-monday-to-thursday/)、反対: [IG](https://www.ig.com/de/trading-strategien/goldpreis-_-strategie--der-freitags-effekt-210907) | 8 番 |
| 12 月半ばから 1 月 20 日ごろまで上がる | 26 年中 19 年、平均 +2.8 %。1 月は 2010〜2022 年 t 2.28 だが 1981〜2010 年は 0.35 | 期間は後から選ばれた | [Kitco（SocGen）](https://www.kitco.com/news/article/2026-12-08/hunting-season-starts-soon-golds-strongest-buying-window-opens-next-week)、[論文](https://reference-global.com/article/10.2478/ijme-2024-0011?tab=article) | 年 1 回で証明できない |
| 祝祭（ディワリ、春節、イード、クリスマス）の前後に上がる | GLD 2005〜2025 年、合計のシャープ 0.71。単独で有意なのはクリスマスだけ | 費用なし・後付け | [Quantpedia](https://quantpedia.com/cultural-calendars-and-the-gold-drift-are-holidays-moving-gld-etf/) | 回数不足 |
| 月初の 1 日目に上がる | 72 か月で +0.30 % | 複数の日から選んだ | [MQL5 の業者ブログ](https://www.mql5.com/en/blogs/post/785654) | 2026-12-24 に測定済み（続かない） |
### 強制的な売買
| 主張 | 数字 | 費用・未使用期間 | 出典 | 扱い |
|---|---|---|---|---|
| 商品指数の年次の入れ替え（2027 年 1 月 8〜14 日ごろ、金は約 33 億ドルの買い） | 過去の入れ替えでは「価格への影響は証明できない」。金は 2025 年・2026 年とも予想と逆 | - | [Kitco（SocGen）](https://kitco.com/news/article/2026-11-12/gold-could-see-33-billion-buying-index-rebalancing-after-13-decline-societe)、[Yan ほか](https://ideas.repec.org/a/eee/jocoma/v26y2022ics2405851321000295.html) | 12 番（記録だけ） |
| その日の動きが、COMEX の値決め前の 30 分に続く | 1984〜2020 年、1 % 動いた日に約 1bp（t 2.95）。翌朝まで持つと商品全体で約 4bp | 論文は「費用は考えていない」 | [Baltussen ほか（JFE 2021）](https://academicweb.nd.edu/~zda/intramom.pdf) | 費用以下 |
| 証拠金の引き上げ | 値動きの大きさは約 1.5 倍、向きには影響なし | - | [AQR](https://www.aqr.com/library/working-papers/causes-and-consequences-of-margin-levels-in-futures-markets) | 向きには使えない |
| オプション満期、受け渡し、四半期末、公定の値決め（2015 年以降） | 金での検証は見つからない | - | - | 測らない |
### トレンドと他の市場
| 主張 | 数字 | 費用・未使用期間 | 出典 | 扱い |
|---|---|---|---|---|
| つながりの深い市場のトレンドが、数日〜数週間先を予測する | 金を含む 64 先物、2000〜2022 年: シャープ 1.51（単純なトレンド 0.70）。28 先物、2005〜2024 年: 0.364（0.233） | 前者は費用なし、後者は費用込み。どちらも未使用期間 | [arXiv 2308.11294](https://ar5iv.labs.arxiv.org/html/2308.11294)、[2501.07135](https://arxiv.org/html/2501.07135v1) | 10 番（つながりを同じ日の相関で決め、週 1 回の売買に簡単にした） |
| 多くの先物で学習したモデルが、単純なトレンドに勝つ | 1995〜2020 年: 費用なし 2.16 対 0.77。3bp の費用で 2.00 → -0.35 | 未使用期間あり、1 つの大学グループ | [2105.13727](https://ar5iv.labs.arxiv.org/html/2105.13727)、[2112.08534](https://ar5iv.labs.arxiv.org/html/2112.08534) | 11 番（週 1 回の売買に落とす） |
| 金のテクニカル指標・季節・ファンダメンタルの規則 | 多数の規則をまとめて検定すると残らない | - | [Dichtl](https://ideas.repec.org/a/eee/jocoma/v19y2020ics2405851319300716.html)、[同 2020](https://ideas.repec.org/a/eee/finana/v71y2020ics1057521918306227.html) | 否定的 |
### 週末と現物の市場
| 主張 | 数字 | 出典 | 扱い |
|---|---|---|---|
| 週末も動く金（トークン、CME の 1 オンス先物）が、月曜の窓を先に示す | PAXG 75 週末: 決定係数 0.46。再開の瞬間は 0.75 | [weekend-metals-discovery](https://github.com/edgarcoates/weekend-metals-discovery) | 再開の価格に織り込み済み。取れる部分がない |
| 大きな週末の窓は、すぐには埋まらない | 0.5 % 以上の 25 回: 24 時間以内に埋まるのは 44 %（全体 86 %） | [MQL5 の業者ブログ](https://www.mql5.com/en/blogs/post/784106) | 逆張りしない理由にはなる |
| 上海の割高・割安が先を示す | 2005〜2011 年は 1 か月後 +33 ドル、2011〜2015 年は 10 日後 -1 ドル | [LBMA Alchemist 83](https://www.lbma.org.uk/alchemist/issue-83/links-between-the-chinese-and-international-gold-prices) | 符号が続かない |
| インド、ベトナム、トルコの国内価格 | 世界価格に続いて動く。逆は有意でない | 例: [トルコの論文](https://dergipark.org.tr/en/download/article-file/561139) | 使わない |
### AI
| 主張 | 数字 | 出典 |
|---|---|---|
| 言語モデルに売買させる | 実運用 3,505 口座で、利益が出たのは 16.2 % | [arXiv 2609.05663](https://arxiv.org/html/2609.05663) |
| 時系列の汎用モデルをそのまま使う | 160 通りの検証で「変化なし」という予測に 1 つも勝てない | [arXiv 2611.12141](https://arxiv.org/pdf/2611.12141) |
| AI に価格パターンを大量に作らせる | 条件を固定した検証で大半が失速 | [arXiv 2610.17130](https://arxiv.org/pdf/2610.17130) |

## 自分たちで考えて加えた案
- 1 番: 今の順張りの戦略は「上か下に動くこと」に賭けていて、動かない時期に弱い（`external_review_20261225.md`）。これから動くかどうかは、過去の値動きよりオプションの予想変動率の方がよく当てることが、株などで繰り返し確かめられている。だから、オプションが動きを見込む日だけ稼ぐはず。
- 2 番: 数か月の素直なトレンド。ほかの遅い案が、これより良くなければ意味がない。
- 9 番: KIWAMI 口座の金はスワップがかからないので、長く持っても費用が増えない。今の枠組みは 3 日までで金曜に閉じる。

## データの注意
- **`fx_calendar` の `forecast` は、市場の予想ではない。** 雇用統計（千人）で 2023 年 6 月は 1、7 月は -19。市場の予想は約 190 だった。2021 年末〜2023 年は、外れ方が「先月の値をそのまま使う」場合より大きい。ほかの年も混じっていて、2025-05-13 の CPI は -0.3 %（報道では結果の +0.2 % が「予想より弱い」）。指標の「予想との差」を使う研究には使えない。時刻と結果は使える。本番とゲートは時刻しか使っていない。
- XM の 1 時間足（`fx_xm_hist` の H1）は、米国だけが夏時間の約 3 週間、時刻が 1 時間早い。直し方: `server_to_utc_ms(utc_to_server_ms(ts, 'ny_close'), 'eet')`。日足と金の M1 は正しい。
- `fx_xm_hist` の USDHUF 日足 2007-03-12 は安値が 0。

## 担当が出した案のうち、測っていないもの
- 米国株が急落し金も一緒に売られた後の反発（約 10 回しかない）。CME・上海の証拠金の引き上げ、中国人民銀行の買いの中断（1 回）、トルコの週 40 トン以上の売却（1 回）。
- 上海の受け渡しの偏り（交収方向）、上海の出来高の異常。取引所の日報を 1 日ずつ取る必要があり、2026 年 7 月に個人の取引制度が変わった。
- 夏時間のときだけ、上海の夜の開始（13:00 UTC）に米指標の反応が遅れて出る。回数が年 20 回ほど。
