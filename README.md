# 世界かんがい施設遺産（日本）Linked Open Data

**World Heritage Irrigation Structures in Japan as Linked Open Data**

日本にある「世界かんがい施設遺産」60施設（2014〜2026年に認定・登録）の基本情報を、出典付きで、コンピュータが読み取って他のデータとつなげられる形（Linked Open Data）にまとめたデータセットと地図です。

- はじめのページと地図：<https://w3id.org/whis-lod/>（背景を航空写真・色別標高図に切り替え、1945〜1978年の空中写真を重ねて今と比べられます）
- 水をひいた人びと（だれが計画し、造り、直したか。都道府県で地元の先人をさがせます）：https://w3id.org/whis-lod/people.html
- 水系でみる（水源の川がどの海へ注ぐかを地図で）：https://w3id.org/whis-lod/watersystems.html ／ 検証レポート：https://w3id.org/whis-lod/quality.html ／ English：https://w3id.org/whis-lod/en.html
- SPARQL（ブラウザの中で問い合わせ）：https://w3id.org/whis-lod/sparql.html
- データ：[Turtle](docs/whis_japan.ttl)／[JSON-LD](docs/whis_japan.jsonld)／[N-Triples](docs/whis_japan.nt)／[GeoJSON](docs/whis_japan.geojson)／[CSV](data/whis_japan.csv)
- ライセンス：データは CC BY 4.0、プログラムは MIT（[LICENSE](LICENSE)）
- 恒久URI：施設などの URI は w3id.org の恒久URL です（例：<https://w3id.org/whis-lod/resource/WHIS-JP-026>）
- 長期保存：Zenodo（DOI：[10.5281/zenodo.24633762](https://doi.org/10.5281/zenodo.24633762)）

---

## 作成の目的

世界かんがい施設遺産は、建設から100年以上たち、かんがい農業の発展への貢献や当時としての技術の高さなどが認められた歴史的なかんがい施設を、国際かんがい排水委員会（ICID）が認定・登録する制度で、2014年に始まりました。2025年10月時点で21か国・200施設が登録され、そのうち世界最多の56施設が日本にあります（関東農政局の展示資料）。2026年8月には日本の4施設が新たに認定され、日本の施設は60になりました（農林水産省、2026年8月21日発表）。

しかし、施設の情報は、農林水産省・地方農政局・自治体・土地改良区のウェブページやPDFに分かれています。農林水産省の公開ページでは、施設ごとの概要がPDFで提供されていて、座標付きの一覧データ（CSVなど）は見当たりません（2026年11月に確認した範囲）。また、農林水産省の「観光戦略づくりの手引き（概要版）」は、世界かんがい施設遺産について「世間一般からの認知度は低く」と述べています。

そこで、公的資料を1施設ずつ読み、名称・所在地・登録年・建設年などを出典付きで整理しました。地図で場所を確かめられ、施設ごとのURLで Wikidata など他のデータとつなげられるようにしています。

## 収録内容

| 項目 | 値がある施設数（全60施設） | 内容と決め方 |
|---|---|---|
| 名称・都道府県・市町村・登録年 | 60 | 農林水産省の登録施設一覧と、2026年8月21日の認定発表による |
| 施設の種類 | 60 | 水路・用水群・ため池・堰・揚水機場の5つに分類。農林水産省が示す対象施設の例（ダム、ため池などの貯水施設、堰・分水施設、水路など）を参考にした。5つの種類は SKOS の概念として定義し、国連食糧農業機関（FAO）の多言語シソーラス AGROVOC と Wikidata のクラスに結んだ |
| 水源 | 54 | 水を取る川・湖・湧水・地下水。このうち46施設は、水源の川・湖を Wikidata の項目（44件）につないだ。Wikidata に項目が見つからなかった川・湧水は名前だけを記録 |
| 代表地点の名前 | 60 | 座標を取った場所（取水口・堰・池・水門など） |
| 緯度・経度 | 60 | 代表地点の座標（決め方は「データの作り方」の5） |
| 代表地点の住所 | 60 | 代表地点の座標から、国土地理院の逆ジオコーダ（地理院地図の住所表示の機能）で求めた市区町村と大字。川の上の堰などは、施設の所在地とされる市町村と違うことがある |
| 代表地点の住所LOD・統計LOD | 60 | 代表地点の大字・町丁目を住所LOD（Linked Open Addresses Japan）の IRI に（59地点は大字・町丁目、残りは住所LODに大字の項目がないため市区町村）、市区町村を統計LOD（e-Stat）の標準地域コードの IRI（58市区町村）につないだ。住所LODは、LODチャレンジ2026の応募作品「住所 de ジグソーパズル」も使っているデータ。統計LODの標準地域コードを介して、国勢調査などの統計とつなげられる |
| 代表地点の標高 | 60 | 国土地理院の標高タイル（地理院タイル）から求めた、東京湾平均海面からの高さ（m）。細かいものから順に 1mメッシュ（DEM1A）→5mメッシュ（DEM5A→DEM5B→DEM5C）→10mメッシュ（DEM10B）の値を使った（池や川の水面などで細かいメッシュの値がないときは、次のメッシュ）。どの標高モデルの値かも記録した。地理院地図の標高表示と照合した結果は「データの作り方」の9 |
| 昔の空中写真があるか | 60 | 代表地点で、国土地理院の空中写真（1945〜1950年：2施設、1961〜1969年：53施設、1974〜1978年：60施設）の画像があるかを確かめて記録した（`data/point_terrain.csv`） |
| 建設年 | 41 | 年と一緒に、それが何の年か（着工・完成・供用開始など）を記録 |
| 建設時期（年が資料にないもの） | 18 | 資料に西暦の年がない施設は、資料の表現（「およそ400年前に建設」「4世紀前半に築造」など）のまま記録した。年に換算はしていない。建設年と合わせると59施設 |
| 管理者 | 43 | 土地改良区など |
| 英語名 | 59 | 農林水産省の英語の紹介資料にある施設一覧（World Heritage Irrigation Structures）と、各施設の施設概要PDFにある英語表記。どちらにも英語表記がない施設は空欄 |
| かんがい面積 | 32 | いまの面積だけを入れた。資料の差が1割以内なら1つを採り、1割より違うものは空欄にした。昔の面積や、資料ごとの値は「資料に書かれた数字」にある（一部の水路だけの値も含めると、いまの面積がわかるのは37施設） |
| Wikidata へのリンク（同じ施設） | 60 | 遺産と同じ範囲の項目だと確認できたものだけ。60施設を確認し、このうち31施設は Wikidata に項目がなかったので、作成者が2026年11〜12月に項目を新しく作った。同じ範囲の項目がない施設は0施設 |
| Wikidata へのリンク（構成施設） | 12 | 遺産の一部分（用水群の中の水路、水路橋、水門など）だけが Wikidata にある場合は、「同じ」とせず構成施設として結んだ |
| Wikidata からこのデータへのリンク | 60 | Wikidata の項目の「詳細情報URL」（P973）から、このデータの施設ページにリンクしている施設。Wikidata で日本の世界かんがい施設遺産として記録されている項目は60件（2027-01-02に確認。毎月確認し、検証レポートに出す） |
| 写真 | 17 | つながっている Wikidata の項目に登録されている Wikimedia Commons の写真（22枚）。撮影者とライセンスを一緒に記録し、ページでは押すと大きく表示される |
| ほかのデータベース・百科事典 | 37 | つながっている Wikidata の項目にある外部ID・記事（ウィキペディア日本語版、OpenStreetMap、GeoNames、国立国会図書館典拠、国指定文化財等データベース、文化遺産オンライン。73件） |
| 造った人 | 50 | 計画・設計・工事・命令・改修などで関わった人と組織（75人と2組織、つながり84件）。1件ごとに、役割、いつ、したこと、確かさ（資料が言い伝えとして書いているもの7件は「伝承」）、出典を記録した。名前が見つからなかった10施設も、資料に何が書かれているかを記録した（`data/builders_unknown.csv`）。41人は Wikidata の項目につないだ |
| 始めた人 | 43 | 最初に言い出したのが、治める側（領主・藩・幕府・国など。23施設）か、地元の人（19施設）か、僧（1施設）かを、根拠と出典つきで分けた。資料からわからない17施設は「不明」と記録した。分けたのは作成者の判断 |
| いま守っている人 | 38＋10 | 農家や地元の団体が守っていると資料に書いてある38施設と、問い合わせ先が農家の団体になっている10施設を、分けて記録した。ほかに県が管理する施設が1つ、わからない施設が11ある |
| 資料に書かれた数字 | 59 | 工事を始めた年・できた年、工期、長さ、働いた人の数（多くは延べ）、かんがい面積、貯水量（281件、資料122件）。1件ごとに、いつの値か、資料の言葉の短い抜き書き、出典を付けた。資料どうしで数字が違うところ（14か所）は、どちらも残した。抜き書きのうち258件は、出典の本文にあることをプログラムで確かめた |
| 学習指導要領とのつながり | 50 | 造った人の名前がわかる施設を、学習指導要領LODの小学校4年社会「地域の発展に尽くした先人」の項目につないだ（つなぐ判断は作成者） |
| 農地取引価格LODとのつながり | 59 | 代表地点がある市区町村の、農地取引価格LOD の項目。施設ページには農地の取引価格（33施設）と、米の収量からみた値（56施設）を出典つきで表示。市区町村全体の値で、施設の受益地の値ではない |
| 出典URL | 60 | すべての施設に1つ以上。重複を除くと156の資料 |

### このデータでわかること（例）

- **殿さまが始めた用水を、いまは地元が守っています。** 藩や幕府、国の側が始めた23施設のうち、少なくとも18施設は、いま農家や地元の団体が守っていると資料に書いてあります。最初に言い出したのが地元の人だった施設も、わかる43施設のうち19あります。数え方と、言えないことは[くらべたページ](https://w3id.org/whis-lod/origins.html)に書きました。
- **60施設のうち50施設で、造った人の名前が見つかりました。** 藩主や武士だけでなく、村の名主、商人、農民、僧、外国の技術者もいます。たとえば上江用水路（新潟県）の下鳥冨次郎は、祖父、父に続く3代目として、自分の田畑を売って工事の費用にあてました。
- **3か月で掘った用水も、130年かけた用水もあります。** 拾ヶ堰（長野県）は約15kmを3か月で、上江用水路（新潟県）は130年（約200年とする資料もあります）をかけて掘られました。工期がわかる31の工事のうち、1年以内に終えたと資料に書かれているものが7、10年以上かかったものが5あります。図と、言えないことは[工期と数字のページ](https://w3id.org/whis-lod/facts.html)に書きました。
- **水を引く田畑が大きく減った用水もあります。** 大和川分水築留掛かり（大阪府）は造ったころの4,000haが約226haに、長野堰用水（群馬県）は最盛期の1,700haが340haになりました。逆に安積疏水（福島県）は、できたころの約3,000haから約9,570haに広がりました。
- **いちばん多くの遺産に名前が出てくるのは伊奈忠次で、5施設**に関わっています（天狗岩用水、備前渠用水路、寺谷用水、北山用水、葛西用水）。
- **利根川は4つの遺産の水源**です（見沼代用水・天狗岩用水・備前渠用水路・葛西用水）。水源を Wikidata の「利根川」の項目につないでいるので、[SPARQLのページ](https://w3id.org/whis-lod/sparql.html)で同じ川の遺産をまとめて取り出せ、Wikidata にある川の長さや流域面積とも組み合わせられます。支流の烏川から水を引く長野堰用水を合わせると、**利根川水系の水を引く遺産は5つ**です（[水系でみる](https://w3id.org/whis-lod/watersystems.html)）。
- **建設の年が一つに決まる施設のうち、最も古いのは久米田池（738年）**です。年が一つに決まらない施設は、建設年を空欄にして、資料の表現を「建設時期」に記録しています。その中には、崇神天皇陵堀（4世紀前半に築造）、狭山池（1,400年前に築造）、満濃池（大宝年間＝701〜704年に築造）のように、さらに古いものがあります。
- **都道府県別では、静岡県が7施設で最も多い**です（2026年認定の小笠地域かんがい用水群を含む）。
- **代表地点の標高は、約6mから約1,218mまで**あります。いちばん高いのは滝之湯堰・大河原堰（長野県茅野市、約1,218m）、次が村山六ヶ村堰疏水の東沢頭首工（山梨県北杜市、約1,165m）です。いちばん低いのは葛西用水の松伏溜井（約6m）と小笠地域かんがい用水群の十内圦（約6m）です。いずれも「代表地点1点」の標高で、施設全体の高さの範囲ではありません。

## データの形（技術的な説明）

この節は、データを使う人向けの説明です。`schema:name` のような英字の名前は、世界で共通に使われている語彙（ボキャブラリ）の名前です。既存の語彙を優先して使い、足りない項目だけ、このデータセット独自の語彙 `whis:` を作りました（[独自語彙の説明](docs/ontology.html)）。

| 表すこと | 使った語彙 |
|---|---|
| 施設のクラス | `whis:HeritageIrrigationStructure`（schema.org の `schema:LandmarksOrHistoricalBuildings` の下位クラス） |
| 名称 | `schema:name`、`rdfs:label`（日本語・英語） |
| 所在地 | `schema:addressRegion`（都道府県）、`schema:addressLocality`（市町村）、`whis:prefectureCode`（都道府県コード、ISO 3166-2:JP）、`schema:containedInPlace`（都道府県の Wikidata 項目） |
| 座標 | GeoSPARQL（`geo:hasGeometry`、`geo:asWKT`）と W3C Basic Geo（`wgs84:lat`、`wgs84:long`）の両方 |
| 年 | `whis:registeredYear`（登録年）、`whis:builtYear`（建設年）、`whis:builtYearBasis`（何の年か）、`whis:builtPeriod`（年が資料にないときの建設時期） |
| 施設の情報 | `whis:facilityType`（種類）、`whis:waterSource`（水源）、`whis:managedBy`（管理者）、`whis:irrigatedArea`（かんがい面積）、`whis:representativePoint`（代表地点）、`whis:pointAddress`（代表地点の住所） |
| 水源 | `whis:waterSource`（Wikidata の川・湖の項目）、`whis:waterSourceName`（資料の表記） |
| 出典・注記 | `dcterms:source`、`rdfs:comment` |
| Wikidata とのつながり | `owl:sameAs`（同じ施設だと確認できたものだけ）、`schema:hasPart`（遺産の一部分＝構成施設） |
| 写真 | `schema:image` → `schema:ImageObject`（`schema:contentUrl`、`schema:creditText`＝撮影者、`schema:license`、`schema:about`＝写っている Wikidata の項目） |
| 施設の種類（SKOS） | `whis:facilityCategory` → `skos:Concept`（`skos:closeMatch`・`skos:exactMatch`・`skos:broadMatch` で AGROVOC と Wikidata のクラスへ） |
| 代表地点の住所・市区町村 | `whis:pointAddressArea`（住所LOD の IRI）、`whis:pointMunicipality`（統計LOD の標準地域コードの IRI。例：`sac:C04215-20190201`＝大崎市） |
| 代表地点の標高 | `whis:pointElevation`（m、`xsd:decimal`）、`whis:pointElevationSource`（DEM5A・DEM10B など） |
| ほかのデータベース | `rdfs:seeAlso`（「同じ施設」の Wikidata 項目にある GeoNames・OpenStreetMap・国立国会図書館典拠などのURL。28施設） |
| 造った人 | `whis:contributor` → `schema:Person`・`schema:Organization`（https://w3id.org/whis-lod/people#WHIS-P-001 の形）。役割・したこと・いつ・確かさ・出典は `prov:qualifiedAttribution` → `prov:Attribution`（`prov:agent`、`prov:hadRole`＝SKOS の概念、`whis:contribution`、`whis:contributionPeriod`、`whis:certainty`、`dcterms:source`）。人物だけを取り出したものは https://w3id.org/whis-lod/people.ttl |
| 始めた人・いま守っている人 | `whis:origin` → `prov:Activity`（`whis:originType`＝SKOS の概念、`whis:originBasis`、`whis:certainty`、`prov:wasAssociatedWith`、`dcterms:source`）、`whis:caretaking` → `prov:Activity`（`whis:caretakerType`＝SKOS の概念、`whis:caretakerName`、`whis:caretakerEvidence`、`dcterms:source`） |
| 資料に書かれた数字 | `whis:sourcedValue` → `whis:SourcedValue`（`rdf:value`、`qudt:unit`＝QUDT の単位、`whis:valueKind`・`whis:valueTime`＝SKOS の概念、`whis:valuePart`、`whis:quotation`、`whis:checkedBy`、`dcterms:source`）。https://w3id.org/whis-lod/resource/WHIS-JP-019#fact-1 のように、数字1つごとに URI がある |
| 学習指導要領・農地 | `whis:curriculumItem`（学習指導要領LOD の IRI）、`whis:farmlandArea`（農地取引価格LOD の市区町村の IRI） |
| データの品質と来歴 | W3C Data Quality Vocabulary（<https://w3id.org/whis-lod/quality.ttl>。出典のある割合、項目ごとの値がある割合、標高の一致率、Wikidata との座標の一致率、リンクが開ける割合など）、PROV-O（`prov:wasDerivedFrom`・`prov:wasGeneratedBy`）、`dcat:version`。変更は [CHANGELOG.md](CHANGELOG.md) |
| データセット全体の説明 | DCAT（`dcat:Dataset`、`dcat:Distribution`）、`dcterms:license`、`dcterms:creator`、`dcterms:modified`。ほかのデータとのつながりの数は VoID（<https://w3id.org/whis-lod/void.ttl>、`void:Linkset`）で、地図のページには検索エンジン向けに schema.org の `Dataset` を埋め込んでいる |

施設ごとのURL（例：https://w3id.org/whis-lod/resource/WHIS-JP-026 ＝満濃池）は w3id.org の恒久URLで、GitHub Pages のページに転送されます。ブラウザで開くと、その施設の説明ページが表示されます。プログラムから `Accept: text/turtle` や `Accept: application/ld+json` を付けて開くと、Turtle や JSON-LD が返ります（例：`curl -L -H "Accept: text/turtle" https://w3id.org/whis-lod/resource/WHIS-JP-026`）。ページには、検索エンジンなどが読み取れる形（schema.org の JSON-LD）でもデータを埋め込んでいます。施設ごとの Turtle・JSON-LD ファイル（例：<https://w3id.org/whis-lod/resource/WHIS-JP-026.ttl>）もあり、ページの `<link rel="alternate">` からたどれます。

### データの形のチェック（SHACL）

データがどんな形であるべきか（IDの形、登録年の型、座標の範囲、出典URLが必ずあること、「同じ施設」と「構成施設」に同じ項目を入れないこと など）を、SHACL という決まった書き方で [`shapes/whis_shapes.ttl`](shapes/whis_shapes.ttl) に書いています（公開版：<https://w3id.org/whis-lod/shapes.ttl>）。サイトを作り直すたびに自動でチェックし、結果を https://w3id.org/whis-lod/shacl_report.txt に出しています。今回の結果：**合格**

### SPARQL の例

[SPARQLのページ](https://w3id.org/whis-lod/sparql.html)では、インストールなしでブラウザの中で問い合わせができます（例：都道府県ごとの件数、同じ川から水を引く遺産、建設年が古い順、出典の発行元ごとの資料数）。このデータから取り出した Wikidata の項目を使って、Wikidata 側の情報（川の長さ・流域面積、ウィキペディアの記事や画像、川がどの本流・海へ注ぐか）と組み合わせる例もあります。たとえば「河口・流出先」（P403）をたどると、足羽川 → 日野川 → 九頭竜川 → 日本海、奈良井川 → 犀川 → 信濃川 → 日本海 のように、遺産の水がどの水系に属するかがわかります。

`scripts/run_queries.py` を使うと、次の問い合わせを自分のパソコンで実行することもできます（Python の rdflib を使います）。

- Q1 都道府県ごとの登録数
- Q2 登録年ごとの件数
- Q3 座標も Wikidata へのリンクもない施設の数
- Q4 同じ川から水を引く遺産
- Q5 建設年が古い順（上位10件）
- Q6 建設から登録までの年数（長い順・上位10件）
- Q7 施設の種類ごとの件数
- Q8 2つ以上の遺産に関わった人
- Q9 工期の短い順

~~~
pip install rdflib
python scripts/run_queries.py --ttl docs/whis_japan.ttl --base https://w3id.org/whis-lod/
~~~

### データを使う（例）

~~~python
# Python：表として読む（pandas）
import pandas as pd
df = pd.read_csv("https://w3id.org/whis-lod/whis_japan.csv")
print(df.groupby("prefecture").size().sort_values(ascending=False).head())

# Python：工期の短い順に並べる（資料の言葉と出典つき）
f = pd.read_csv("https://w3id.org/whis-lod/facts.csv")
print(f[f["kind"] == "工期"].sort_values("value")[["id", "part_ja", "value", "quote_ja", "source_url"]].head())

# Python：Linked Open Data として読む（rdflib）
from rdflib import Graph
g = Graph().parse("https://w3id.org/whis-lod/whis_japan.ttl")
for row in g.query("""PREFIX schema: <https://schema.org/> PREFIX whis: <https://w3id.org/whis-lod/ontology#>
  SELECT ?name ?elev WHERE { ?s schema:name ?name ; whis:pointElevation ?elev . FILTER(LANG(?name)="ja") }
  ORDER BY DESC(?elev) LIMIT 5"""):
    print(row.name, row.elev)
~~~

- 地図ソフト（QGIS など）：https://w3id.org/whis-lod/whis_japan.geojson をそのままレイヤとして読み込めます。
- 施設1件だけ：https://w3id.org/whis-lod/resource/WHIS-JP-026.jsonld のように、施設ごとの JSON-LD・Turtle があります。

## データの作り方

1. **数値は、出典の資料に書かれているものだけ**を入れました。「約400年前」「大宝年間（701〜704年）」のように年が一つに決まらない場合や、資料によって年が違う場合は、建設年を空欄にし、資料の表現を「建設時期」の欄に残しました（資料によって違うときは、注記に両方を書きました）。建設年には、それが何の年か（着工・完成・開削・築造など）を必ず添えています。
2. **資料によって値が違う場合**（例：明治用水のかんがい面積 4,500ha と 6,000ha、見沼代用水の長さ 60km と 80km）は、消さずに、どちらも `data/facts.csv` に出典つきで残しました。施設の表（`whis_japan.csv`）のかんがい面積は「いま」の値だけで、資料の差が1割以内なら1つを採り、1割より違うときは空欄にします。この決まりに合わない行があると、公開されません。
3. 名称は認定時の正式名称にそろえました（例：2026年4月の申請時は「日根荘のかんがい用水群」、8月の認定時は「日根荘大木のかんがい用水群」）。
4. 変換用のプログラムは、登録基準（建設から100年以上）と合わない建設年、何の年かが書かれていない建設年、日本の範囲から外れた座標などを自動で見つけて知らせます。
5. 座標は、施設の範囲（水路の全長など）ではなく、**代表地点の1点**です。代表地点（取水口・堰・池など）を国土地理院の航空写真で目で確かめ、座標入力ツール（`tools/pick_coords.html`）で1点ずつ入力しました。
6. Wikidata の項目と「同じ施設」としてつなぐのは、候補を1件ずつ開いて、名前・場所・説明から同じ施設だと確かめられたものだけです。遺産の一部分だけが Wikidata にある場合は「同じ」にせず、構成施設として結んでいます。
7. 水源の川・湖は、Wikidata の項目の名前・説明・所在地（都道府県）を確かめてからつないでいます。
8. 写真と外部ID・記事は、つながっている Wikidata の項目（画像 P18、OpenStreetMap P402、GeoNames P1566、国立国会図書館典拠 P349、国指定文化財等データベース P4275、文化遺産オンライン P12144、ウィキペディア日本語版の記事）から集め、`data/images.csv` と `data/external_links.csv` に取得日と一緒に保存しました。写真の撮影者とライセンスは Wikimedia Commons のファイル情報から写しています。写真が構成施設のもの（例：御坂サイフォン橋）のときは、ページにそのことを書いています。
9. 代表地点の標高は、国土地理院「標高タイルの詳細仕様」（https://maps.gsi.go.jp/development/demtile.html ）の計算式（画素の色の値 x＝2^16R＋2^8G＋B から、分解能0.01mで標高を求める。無効値は (128, 0, 0)）で、PNG形式の標高タイルから求めました。求めた値は、地理院地図の標高表示（国土地理院の標高API）と照合しました（60地点中60地点で、使われた標高モデルの種類と値（APIの単位に丸めた値）が一致。2026-11-23照合）。
10. 施設の種類と AGROVOC・Wikidata の対応は、AGROVOC の検索API と Wikidata の項目（ラベル・説明・上位クラス）を見て作成者が決めました。意味の範囲が完全には同じと言えないものは `skos:closeMatch`、相手のほうが広いもの（ため池 → AGROVOC の water reservoirs）は `skos:broadMatch` にしています。
11. 住所LODの IRI は、代表地点の住所（大字・町丁目）から住所LODの階層（都道府県→市区町村→大字・町丁目）をたどって見つけ、IRI が実際に開けることを確かめました（郡の名前・「大字」の有無・丁目の数字の書き方の違いを合わせた）。統計LODの標準地域コードは、住所LODの住所コードの上5桁（市区町村コード）から、統計LODの SPARQL で発行日がいちばん新しい項目を選びました（2026-11-23）。
12. 造った人は、農林水産省の施設概要と、国・県・市町村などの資料を1施設ずつ読み、造ることに関わったと書かれている人だけを記録しました。「したこと」は資料の文を写さず、短くまとめ直した文です。資料の読み取りと下書きには生成AI（Claude）を使い、人名・年・数字が資料の本文にあることをプログラムで照合し、合わなかったところは資料を見て確かめました。Wikidata とは、名前に加えて、立場や生没年、関わった施設が合う人だけをつなぎました。
13. 農地取引価格LOD とは、代表地点の市区町村コードでつなぎ、相手の SPARQL の窓口で項目があることを確かめました（`scripts/farmland_links.py`。毎月のリンク確認のときに値も新しくします）。
14. 資料に書かれた数字（`data/facts.csv`）は、1行に1つの数字と1つの出典を書き、資料の言葉の短い抜き書きを付けました。抜き書きが出典の本文にあることは、`python scripts/check_facts.py` でだれでも確かめられます（2027年1月2日に258件すべて一致）。文字が画像になっている資料などの22件は、この方法では確かめられないので、読み取ったあとに文字認識（OCR）などでもう一度確かめました。資料の読み取りと下書きには生成AI（Claude）を使いました。工期の「3年半」は42か月のように月に直しています。

## 続けて公開・更新するための計画

| いつ | 何をするか | どうやって |
|---|---|---|
| 毎年、新しい認定が発表されたとき（2026年は8月21日に農林水産省が発表） | 新しい施設を追加する | 下の「更新手順」。座標・標高・空中写真の確認・ページ作成・チェックは自動 |
| 毎月1日 | 出典URL・外部リンク・写真・住所LODが開けるかと、Wikidata 側の記録（日本の遺産の項目数・このデータへのリンク）を確かめる | GitHub Actions（`.github/workflows/linkcheck.yml`）が `scripts/check_links.py`（と `scripts/wikidata_sync.py`）を実行し、結果を検証レポート（<https://w3id.org/whis-lod/quality.html>）に出す |
| データを直すたび | データの形のチェック（SHACL）、自動テスト（データの決まり・ページのリンク切れ・出力の並び順など）、座標を直した施設の標高の計算し直し | GitHub Actions が、版を固定したライブラリ（`requirements.txt`）で自動で行い、誤りがあれば公開しない |
| 少なくとも2027年3月31日まで | このURLで公開し続ける（リポジトリ名を変えない・非公開にしない） | — |

引用するときは [`CITATION.cff`](CITATION.cff) の書き方を使ってください（GitHub の「Cite this repository」からも出せます）。Zenodo にも保存しています（DOI：https://doi.org/10.5281/zenodo.24633762 ）。

## 新しい施設が認定されたときの更新手順

1. `data/whis_japan.csv` に1行追加する（IDは続きの番号。出典URLを必ず入れる）
2. `tools/pick_coords.html` をブラウザで開いて座標を入れ、保存したCSVを `python lod.py import` で取り込む
3. `data/whis_japan.csv` を GitHub に上げる

GitHub に上げると、GitHub Actions（[`.github/workflows/build.yml`](.github/workflows/build.yml)）が自動で、CSVのチェック → 新しい施設・座標を直した施設の標高と昔の空中写真の確認（`scripts/terrain.py`。地理院タイルを読む） → RDF・施設ページ・README の作り直し → SHACL のチェック → 自動テスト（`tests/`）を行い、問題がなければ公開サイトに反映します。同じデータからは何度作っても同じファイルになるように、日付には「データや作り方を最後に変えた日」を使い、出力の並び順も固定しています（変更の差分が読みやすくなります）。座標を直したのに標高が古いままにならないよう、標高は「求めたときの座標」と今の座標が同じときだけ使います。手元で確かめたいときは `python lod.py build` でも同じことができます。

## ファイル構成

~~~
lod.py                     作業用のコマンド（setup / wikidata / import / build / status）
data/whis_japan.csv        元データ（編集するのはこのファイルだけ）
data/images.csv            写真の一覧（Wikimedia Commons のファイル・撮影者・ライセンス・取得日）
data/external_links.csv    ほかのデータベース・百科事典へのリンク（Wikidata から。取得日つき）
data/point_terrain.csv     代表地点の標高と、昔の空中写真があるか（地理院タイルから。取得日つき）
data/address_links.csv     代表地点の住所LOD・統計LOD（標準地域コード）の IRI（取得日つき）
data/river_flow.csv        水源の川がどこへ流れるか（Wikidata の P403 を写したもの。取得日つき）
data/river_mouth.csv       海へ注ぐ川の河口の座標（Wikidata の P625 を写したもの。取得日つき）
data/wikidata_labels.csv   水源の川・湖の Wikidata の日本語名（取得日つき）
data/people.csv            造った人（人物・組織。立場、生没年、Wikidata の項目）
data/builders.csv          施設と造った人の関わり（役割、いつ、したこと、確かさ、世紀、出典）
data/builders_unknown.csv  造った人の名前が見つからなかった施設と、資料に書かれていること
data/origins.csv           だれが始めたか（治める側・地元・僧・不明。根拠、確かさ、出典）
data/caretakers.csv        いまだれが守っているか（種類、名前、根拠の種類、出典）
data/facts.csv             資料に書かれた数字（工期・長さ・面積など。いつの値か、抜き書き、出典、確かめ方）
data/farmland_links.csv    代表地点がある市区町村の、農地取引価格LOD の IRI と値（取得日つき）
data/curriculum_links.csv  学習指導要領LOD の項目
docs/                      GitHub Pages で公開するもの（build_site.py が作る）
  index.html               地図（登録年のスライダー、再生、水源・名前での絞り込み、現在地から近い順、写真を押すと拡大、背景の切り替え、昔の空中写真の重ね合わせ）
  gsi_layers.js            地図の背景（地理院タイル）と昔の空中写真の切り替え（templates/ から写す）
  resource/*.html          施設ごとのページ（JSON-LD 付き。写真、航空写真・地形の地図、ほかのデータベースへのリンク）
  resource/*.ttl, *.jsonld 施設ごとの機械可読ファイル
  ontology.html            独自語彙と施設の種類（SKOS）の説明
  people.html / people.ttl 水をひいた人びと（造った人のページと Turtle）
  origins.html             60施設の、始めた人といま守っている人をくらべるページ
  facts.html               工期・長さ・面積をくらべるページ（資料で数字が違うところの一覧も）
  whis_japan.ttl / .jsonld / .geojson / .csv
  void.ttl                 データセットとほかのデータとのつながりの説明（VoID）
  sparql.html              ブラウザの中で SPARQL を実行するページ（sparql/ に Oxigraph の WebAssembly 版）
  vendor/leaflet/          地図のライブラリ Leaflet 1.9.4（外部の配信サイトに頼らないよう同梱）
  shapes.ttl / shacl_report.txt   データの形の決まり（SHACL）と、チェックの結果
scripts/
  csv_to_rdf.py            CSV から RDF・GeoJSON を作る（チェック付き）
  check_links.py           出典URL・外部リンクなどが開けるかを確かめる（毎月 GitHub Actions で実行）
  terrain.py               代表地点の標高と昔の空中写真があるかを地理院タイルから求める（標準ライブラリだけで動く）
  build_site.py            docs/ を一式作る
  people_page.py           「水をひいた人びと」と、施設ページの「造った人」「いまの農地」を作る
  origins_page.py          「始めた人と守る人」の検査・RDF・ページを作る
  facts_page.py            「資料に書かれた数字」の検査・RDF・ページを作る
  check_facts.py           数字の抜き書きが、出典の本文にあるかを確かめる
  farmland_links.py        農地取引価格LOD とのつながりを確かめる（毎月 GitHub Actions で実行）
  fetch_wikidata.py        都道府県の Wikidata 項目と、施設の Wikidata 候補を集める
  run_queries.py           SPARQL の例を実行する
queries/sample_queries.rq  SPARQL の例（Wikidata 側で実行する例を含む）
tools/pick_coords.html     座標を確かめて入力するためのツール（航空写真・Wikidata 候補の表示）
shapes/whis_shapes.ttl     データの形の決まり（SHACL）
templates/                 README・LICENSE のひな形（lod.py build が README.md と LICENSE を作る）
tests/test_whis.py         自動テスト（python -m unittest discover -s tests）
scripts/wikidata_sync.py   Wikidata 側の記録を確かめる（毎月。結果は docs/wikidata_backlinks.csv）
requirements.txt           使うライブラリと版（固定）
.github/workflows/build.yml  データを更新すると自動でチェック・テストしてサイトを作り直す設定（テストに通らなければ公開しない）
.github/workflows/linkcheck.yml  毎月1日にリンクを確かめる設定
~~~

## 出典と利用条件

- 主な出典：農林水産省「世界かんがい施設遺産 登録施設の概要」（https://www.maff.go.jp/j/nousin/kaigai/ICID/his/abstruct.html ）と各施設の概要PDF、農林水産省「令和8年度世界かんがい施設遺産の認定について」（2026年8月21日、https://www.maff.go.jp/j/press/nousin/sekkei/260821.html ）、地方農政局・都道府県・市町村・土地改良区の公開資料。施設ごとの出典は、各行の `source_url` にあります。
- 「作成の目的」と「このデータでわかること」の出典：関東農政局「世界かんがい施設遺産」展示資料（https://www.maff.go.jp/kanto/syo_an/seikatsu/tenji/attach/pdf/tokubetutennji7-10.pdf 、2027年1月2日確認）、農林水産省「観光戦略づくりの手引き（概要版）」（https://www.maff.go.jp/j/nousin/kantai/giahs_7/attach/pdf/index-8.pdf ）、香川県「香川県で一番古いダム（貯水池）はどこにあるのですか？」（https://www.pref.kagawa.lg.jp/kasensabo/dam/kabagawa/kiso/ippan05.html ）。
- 各施設のデータは、資料から名称・年・面積などの事実だけを取り出したもので、資料の文章・図・写真は載せていません。
- **写真は、このデータセットのライセンス（CC BY 4.0）の対象外**です。Wikimedia Commons にあるファイルを表示しています（はじめのページの通潤橋の写真 `docs/img/tsujunkyo.jpg` だけは、縮小したものをこのリポジトリに置いています。撮影：masamic、CC BY-SA 3.0、https://commons.wikimedia.org/wiki/File:Tsujyunkyo.jpg ）。各写真の撮影者とライセンス（CC BY、CC BY-SA、パブリックドメインなど）は、写真の下と `data/images.csv` に書いています。使うときは、各写真のライセンスに従ってください。
- 代表地点の住所：国土地理院の逆ジオコーダ（地理院地図で使われている、座標から住所を求める機能）の結果をもとに作成者が整理しました（60地点、2026年11月取得）。地理院地図から呼び出すサーバ側の機能は主に地理院地図からの利用を想定していると、地理院地図の GitHub リポジトリの issue で回答されているため（https://github.com/gsi-cyberjapan/gsimaps/issues/29 ）、自動更新では呼び出していません。
- 農林水産省ウェブサイトのコンテンツは、出典を記載し、編集・加工した場合はそのことを記載すれば利用できます（農林水産省「リンクについて・著作権」https://www.maff.go.jp/j/use/link.html ）。このデータセットは、農林水産省などの資料をもとに作成者が編集・加工して作成したもので、国や自治体が作成したものではありません。
- 地図の背景・航空写真・空中写真・色別標高図・陰影起伏図・標高：地理院タイル（国土地理院、https://maps.gsi.go.jp/development/ichiran.html ）。地理院タイルをリアルタイムで読み込んで表示するウェブサイトは、出典を示せば申請なしで利用できます（国土地理院「承認申請Q&A」Q1-12、https://www.gsi.go.jp/LAW/2930-qa.html ）。色別標高図は「海域部は海上保安庁海洋情報部の資料を使用して作成」、全国最新写真は「GRUS画像（© Axelspace）」を含むことを、地図の出典表示に書いています（地理院タイル一覧の求めによる）。
- 住所LOD（https://uedayou.net/loa/ ）と統計LOD（https://data.e-stat.go.jp/lodw/ 、CC BY 4.0）は、IRI を参照しているだけで、内容は写していません。
- 施設の種類の対応先：AGROVOC（国連食糧農業機関 FAO、https://agrovoc.fao.org/ ）の概念のURIを参照しているだけで、AGROVOC の内容は写していません。
- 学習指導要領LOD（https://w3id.org/jp-cos/ ）は CC BY 4.0 です。項目の IRI と、その項目の文を `data/curriculum_links.csv` に写しました。
- 農地取引価格LOD（https://lod.furrow.land/ 、Furrow）は CC BY 4.0 です。市区町村の IRI・名前と、農地の取引価格（中央値・件数）、米でまかなえる人数の人口に対する比を `data/farmland_links.csv` に写しました。もとの資料は、国土交通省 不動産情報ライブラリ「不動産取引価格情報」、農林水産省「作物統計調査」「食料需給表」、総務省統計局「令和7年国勢調査」で、Furrow が集計・加工したものです。
- Wikidata のデータは CC0 です。水源の川の流れのつながり（P403）、川・湖の日本語名、河口の座標（P625 のうち「河口」と書かれたもの。その区別がない金倉川・駅館川・球磨川・旧北上川は、ただ1つある座標）は Wikidata から写し、`data/river_flow.csv`・`data/river_mouth.csv`・`data/wikidata_labels.csv` に取得日と一緒に保存しています。SPARQL のページでは、Wikidata の公開 SPARQL サービス（https://query.wikidata.org/ ）に問い合わせます。
- SPARQL のページで使っている Oxigraph（https://github.com/oxigraph/oxigraph ）は MIT または Apache-2.0 ライセンスです。
- 地図に使っている Leaflet 1.9.4（https://leafletjs.com/ ）は BSD 2-Clause License です。外部の配信サイトに頼らないよう、docs/vendor/leaflet/ に同梱しています。

## 作成者

abe

代表地点の座標と Wikidata とのつながりは、作成者が航空写真と Wikidata のページを見て1件ずつ確認しました。数値は、各行の出典URLの資料にもとづいています。

（最終更新：2027-01-02）

---

### English summary

This repository publishes the 60 World Heritage Irrigation Structures (WHIS) in Japan, recognized by ICID between 2014 and 2026, as Linked Open Data (Turtle, JSON-LD, GeoJSON and CSV), with source URLs for every record. For 50 of them it also records who planned, designed, built, commissioned or rebuilt the structure (75 people and 2 organization, each with a role, a source and a mark for oral tradition). It reuses schema.org, GeoSPARQL, W3C Basic Geo, DCMI Terms, DCAT and PROV-O, and defines a small `whis:` vocabulary only where needed (registration year, built year and its basis, facility type, water source, managing organization, irrigated area, representative point). Figures found in the sources (construction period, length, labour, irrigated area, storage; 281 in total) are published one by one with a short quotation, the time they refer to and their source, and where sources disagree both figures are kept. Links to Wikidata (`owl:sameAs`) are added only after manual verification; components that exist in Wikidata are linked with `schema:hasPart`, and water sources are linked to Wikidata river and lake items. Data shapes are validated with SHACL on every build (GitHub Actions), and an in-browser SPARQL page (Oxigraph/WebAssembly) is provided. Photos from Wikimedia Commons (via Wikidata P18) are shown with their creators and licenses (`schema:ImageObject`), and external identifiers found in the linked Wikidata items (OpenStreetMap, GeoNames, NDL, Japanese cultural heritage databases, Japanese Wikipedia) are published as `rdfs:seeAlso` links. Facility types are modelled as a SKOS concept scheme mapped to FAO AGROVOC and Wikidata classes. The elevation of each representative point is derived from GSI DEM tiles (DEM1A, then DEM5A/5B/5C, then DEM10B) and cross-checked against the GSI elevation service. The map lets users switch to current aerial imagery and a colour relief map, and overlay historical aerial photographs (1945–1950, 1961–1969, 1974–1978) from GSI to compare land use around each structure. Linksets are described with VoID, and the landing page embeds a schema.org `Dataset` description. Each representative point is also linked to its address area in Linked Open Addresses Japan and to its municipality's standard area code in the e-Stat statistical LOD, so the data can be joined with official statistics. Data: CC BY 4.0 (photos keep their own licenses). Code: MIT.
