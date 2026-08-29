# Part Specification: Simple Dark Fantasy Closed Helmet

```text
Part ID：
helmet_closed

部品名：
シンプルなDark Fantasy密閉型兜

Blender Modeling Unit：
兜本体、固定状態の面頬、顎部、蝶番、首元Flangeを含む、装着状態の兜一式

XWearでの格納先：
simple_armor_helmetアクセサリー（Head Bone追従）

対象Side：
center

Mirror方針：
左右対称を基本とする単一中心部品。画像生成後のGeometryはBlenderで必要に応じて左右対称化する

含める範囲：
丸みのある頭頂Shell、細いCenter Ridge、完全に顔を覆うVisor、横長のVision Slit、
左右の単純なHinge Housing、顎部Bevor、短い後頭部、首元Flange

除外する範囲：
頭部、顔、目、肌、髪、首、Gorget、肩鎧、胴鎧、布、鎖帷子、武器、その他すべての装備

隣接部品との境界：
兜下端のFlangeがGorget上端へ外側からわずかに重なる。Gorgetとは結合せず、首を回転できる
Clearanceを保つ

開口部・内側・厚み：
下側に頭と首を通す連続した開口を持つ中空Shell。Vision Slitの奥は暗い空洞で、人物の顔や目を
含めない。板として自然で均一な厚みを持つ。通気孔はShape生成後にBlenderで追加する

装着時の形：
承認済みMasterと同じ直立方向、頭部を包むCompactな卵形Silhouette、顔面だけ少し前へ張り出す。
誇張せず、Head Bone原点を基準に配置しやすい形を保つ

変形方針：
剛体。XWearでは単一のHead Boneへ追従するAccessoryとして扱う

Geometryとして必ず保持するDetail：
Compactな卵形Silhouette、Dome、Center Ridge、閉じたVisor、十分に太いVision Slit、主要なVisor境界、
左右の大きなHinge Housing、Bevor、首元Flange

Geometry生成で単純化するDetail：
Vision Slitは奥行きが明確な単一の太い横長開口にする。HingeはRivetを除いた単純な円盤状Housingに
する。薄いEdgeはSilhouetteを変えない範囲で厚く読みやすくする

BlenderまたはTexture工程へ延期するDetail：
縦長通気孔、小Rivet、浅い溝、金属板の微細な継ぎ目、傷、Edge Wear、汚れ。通気孔はBlenderで
BooleanとArrayを使って追加する

Material Look（後工程）：
Cool Dark Grayの鈍いSteel、低Gloss、控えめな擦り傷、わずかなEdge Wear、Hinge RivetだけMuted Brass

見えない面の補完：
MasterのFront、Left、Back、Rightを相互参照し、内側は装飾のない単純な面として保守的に補完する。
外形、Center Ridge、Visor、蝶番、Flangeの位置を4方向で一致させる

避ける要素：
顔、目、髪、肌、開いたVisor、透明Visor、光る目、角、羽根、Plume、Crest、Spike、王冠、
Skull意匠、紋章、過剰なGold、文字、Logo、追加装備、特定作品の既存兜の複製
```
