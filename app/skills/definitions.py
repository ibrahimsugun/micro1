"""Job ve skill tanımları.

Her skill: id (str) = ikon dosya adı (skillicon_LL_TTTT), name (görünen isim).
icons.py bu id'yi KO_Skill_Icons/all/{id}.png olarak yükler.
"""

# ---------------------------------------------------------------------------
# WARRIOR
# ---------------------------------------------------------------------------
WARRIOR_SKILLS = [
    # Ağaç 1055 (Kılıç/Saldırı)
    {"id": "skillicon_05_1055",  "name": "Hoodwink"},
    {"id": "skillicon_10_1055",  "name": "Shear"},
    {"id": "skillicon_15_1055",  "name": "Cutting"},
    {"id": "skillicon_20_1055",  "name": "Leg Cutting"},
    {"id": "skillicon_25_1055",  "name": "Carving"},
    {"id": "skillicon_30_1055",  "name": "Sever"},
    {"id": "skillicon_35_1055",  "name": "Prick"},
    {"id": "skillicon_40_1055",  "name": "Multiple Shock"},
    {"id": "skillicon_45_1055",  "name": "Cleave"},
    {"id": "skillicon_50_1055",  "name": "Mangling"},
    {"id": "skillicon_55_1055",  "name": "Killer"},
    {"id": "skillicon_57_1055",  "name": "Sword Aura"},
    {"id": "skillicon_60_1055",  "name": "Sword Dancing"},
    # Ağaç 1056 (Savunma)
    {"id": "skillicon_05_1056",  "name": "Hinder"},
    {"id": "skillicon_10_1056",  "name": "Resist"},
    {"id": "skillicon_15_1056",  "name": "Arrest"},
    {"id": "skillicon_20_1056",  "name": "Endure"},
    {"id": "skillicon_30_1056",  "name": "Binding"},
    {"id": "skillicon_35_1056",  "name": "Bulwark"},
    {"id": "skillicon_40_1056",  "name": "Immunity"},
    {"id": "skillicon_45_1056",  "name": "Provoke"},
    {"id": "skillicon_50_1056",  "name": "Descent"},
    {"id": "skillicon_55_1056",  "name": "Evading"},
    {"id": "skillicon_60_1056",  "name": "Sacrifice"},
    # Ağaç 1057 (Özel)
    {"id": "skillicon_10_1057",  "name": "Rise"},
    {"id": "skillicon_15_1057",  "name": "Outrage"},
    {"id": "skillicon_20_1057",  "name": "Pain Killer"},
    {"id": "skillicon_25_1057",  "name": "Warrior 3 (25)"},
    {"id": "skillicon_30_1057",  "name": "Restoration"},
    {"id": "skillicon_31_1057",  "name": "Blaze Killer"},
    {"id": "skillicon_35_1057",  "name": "Blade Of Hate"},
    {"id": "skillicon_40_1057",  "name": "Return To Life"},
    {"id": "skillicon_50_1057",  "name": "Regeneration"},
    {"id": "skillicon_55_1057",  "name": "Frenzy"},
    {"id": "skillicon_60_1057",  "name": "Blade Of Hell"},
    # Ağaç 1065-1068 (İleri)
    {"id": "skillicon_00_1068",  "name": "Boldness"},
    {"id": "skillicon_02_1068",  "name": "Scream"},
    {"id": "skillicon_05_1068",  "name": "Warrior İleri (5)"},
    {"id": "skillicon_10_1068",  "name": "Warrior İleri (10)"},
    {"id": "skillicon_15_1068",  "name": "Exceed Break"},
    {"id": "skillicon_20_1068",  "name": "Shock Stun"},
    {"id": "skillicon_21_1068",  "name": "Inevitable Muderus"},
    {"id": "skillicon_70_1065",  "name": "Howling Sword"},
    {"id": "skillicon_70_1066",  "name": "Iron Skin"},
    {"id": "skillicon_70_1067",  "name": "Berserker"},
    {"id": "skillicon_75_1065",  "name": "Blooding"},
    {"id": "skillicon_75_1066",  "name": "Wall Of Iron"},
    {"id": "skillicon_75_1067",  "name": "Berserk Echo"},
    {"id": "skillicon_80_1065",  "name": "Hell Blade"},
    {"id": "skillicon_80_1066",  "name": "Iron Body"},
    {"id": "skillicon_80_1067",  "name": "Hp Booster"},
    {"id": "skillicon_81_1067",  "name": "Battle Cry"},
    {"id": "skillicon_82_1067",  "name": "Cry Echo"},
]

# ---------------------------------------------------------------------------
# ROGUE (Asas + Okçu birlikte — job'a göre ayrılır)
# ---------------------------------------------------------------------------
ASAS_SKILLS = [
    # Ağaç 1075 (Dagger)
    {"id": "skillicon_00_1075",  "name": "Through Shot"},
    {"id": "skillicon_05_1075",  "name": "Fire Arrow"},
    {"id": "skillicon_10_1075",  "name": "Poison Arrow"},
    {"id": "skillicon_15_1075",  "name": "Multiple Shot"},
    {"id": "skillicon_20_1075",  "name": "Guided Arrow"},
    {"id": "skillicon_25_1075",  "name": "Perfect Shot"},
    {"id": "skillicon_30_1075",  "name": "Fire Shot"},
    {"id": "skillicon_35_1075",  "name": "Poison Shot"},
    {"id": "skillicon_40_1075",  "name": "Arc Shot"},
    {"id": "skillicon_45_1075",  "name": "Explosive Shot"},
    {"id": "skillicon_50_1075",  "name": "Viper"},
    {"id": "skillicon_52_1075",  "name": "Counter Strike"},
    {"id": "skillicon_55_1075",  "name": "Arrow Shower"},
    {"id": "skillicon_57_1075",  "name": "Shadow Shot"},
    {"id": "skillicon_60_1075",  "name": "Shadow Hunter"},
    # Ağaç 1076 (Rogue 2)
    {"id": "skillicon_00_1076",  "name": "Jab"},
    {"id": "skillicon_10_1076",  "name": "Blood Drain"},
    {"id": "skillicon_15_1076",  "name": "Pierce"},
    {"id": "skillicon_20_1076",  "name": "Shock"},
    {"id": "skillicon_30_1076",  "name": "Illusion"},
    {"id": "skillicon_35_1076",  "name": "Thrust"},
    {"id": "skillicon_40_1076",  "name": "Cut"},
    {"id": "skillicon_45_1076",  "name": "Stealth"},
    {"id": "skillicon_50_1076",  "name": "Vampiric Touch"},
    {"id": "skillicon_55_1076",  "name": "Spike"},
    {"id": "skillicon_56_1076",  "name": "Throwing Knife"},
    {"id": "skillicon_60_1076",  "name": "Asas 2 (60)"},
    # Ağaç 1077 (Scout)
    {"id": "skillicon_00_1077",  "name": "Hide"},
    {"id": "skillicon_05_1077",  "name": "Minor Healing"},
    {"id": "skillicon_10_1077",  "name": "Evade"},
    {"id": "skillicon_15_1077",  "name": "Cat's Eyes"},
    {"id": "skillicon_25_1077",  "name": "Light Feet"},
    {"id": "skillicon_30_1077",  "name": "Safety"},
    {"id": "skillicon_35_1077",  "name": "Lupine Eyes"},
    {"id": "skillicon_36_1077",  "name": "Asas 3 (36)"},
    {"id": "skillicon_48_1077",  "name": "Asas 3 (48)"},
    {"id": "skillicon_60_1077",  "name": "Scaled Skin"},
    # Ağaç 1088 (Asas İleri)
    {"id": "skillicon_00_1088",  "name": "Valor"},
    {"id": "skillicon_02_1088",  "name": "Magic Shield"},
    {"id": "skillicon_05_1088",  "name": "Absoluteness"},
    {"id": "skillicon_10_1088",  "name": "Asas İleri (10)"},
    {"id": "skillicon_15_1088",  "name": "Source Marking"},
    {"id": "skillicon_20_1088",  "name": "Weapon Cancelation"},
    {"id": "skillicon_21_1088",  "name": "Eskrima"},
    # Ağaç 1085-1087 (Archer/Advanced)
    {"id": "skillicon_62_1085",  "name": "Ice Shot"},
    {"id": "skillicon_66_1085",  "name": "Lighting Shot"},
    {"id": "skillicon_70_1085",  "name": "Dark Pursuer"},
    {"id": "skillicon_70_1086",  "name": "Bloody Beast"},
    {"id": "skillicon_70_1087",  "name": "Wild Advent"},
    {"id": "skillicon_75_1085",  "name": "Blow Arrow"},
    {"id": "skillicon_75_1086",  "name": "Blinding"},
    {"id": "skillicon_75_1087",  "name": "Concentration"},
    {"id": "skillicon_80_1085",  "name": "Blinding Strafe"},
    {"id": "skillicon_80_1086",  "name": "Beast Hiding"},
    {"id": "skillicon_80_1087",  "name": "Smoke Screen"},
    {"id": "skillicon_85_1085",  "name": "Power Shot"},
    {"id": "skillicon_85_1086",  "name": "Critical Point"},
]

OKCU_SKILLS = [
    # Archer kısmı (1085 serisi) — asas ile paylaşımlı ama yalnız okçu kullanır
    {"id": "skillicon_62_1085",  "name": "Ice Shot"},
    {"id": "skillicon_66_1085",  "name": "Lighting Shot"},
    {"id": "skillicon_70_1085",  "name": "Dark Pursuer"},
    {"id": "skillicon_70_1086",  "name": "Bloody Beast"},
    {"id": "skillicon_70_1087",  "name": "Wild Advent"},
    {"id": "skillicon_75_1085",  "name": "Blow Arrow"},
    {"id": "skillicon_75_1086",  "name": "Blinding"},
    {"id": "skillicon_75_1087",  "name": "Concentration"},
    {"id": "skillicon_80_1085",  "name": "Blinding Strafe"},
    {"id": "skillicon_80_1086",  "name": "Beast Hiding"},
    {"id": "skillicon_80_1087",  "name": "Smoke Screen"},
    {"id": "skillicon_85_1085",  "name": "Power Shot"},
    {"id": "skillicon_85_1086",  "name": "Critical Point"},
    # 1077 Scout (ortak rogue) — okçu da kullanır
    {"id": "skillicon_05_1077",  "name": "Minor Healing"},
    {"id": "skillicon_10_1077",  "name": "Evade"},
    {"id": "skillicon_15_1077",  "name": "Cat's Eyes"},
    {"id": "skillicon_25_1077",  "name": "Light Feet"},
    {"id": "skillicon_30_1077",  "name": "Safety"},
    {"id": "skillicon_35_1077",  "name": "Lupine Eyes"},
    {"id": "skillicon_36_1077",  "name": "Scout (36)"},
    {"id": "skillicon_48_1077",  "name": "Scout (48)"},
    {"id": "skillicon_60_1077",  "name": "Scaled Skin"},
]

# ---------------------------------------------------------------------------
# MAGE
# ---------------------------------------------------------------------------
MAGE_SKILLS = [
    # Ağaç 1095 (Ateş)
    {"id": "skillicon_03_1095",  "name": "Burn"},
    {"id": "skillicon_06_1095",  "name": "Resist Fire"},
    {"id": "skillicon_09_1095",  "name": "Blaze"},
    {"id": "skillicon_15_1095",  "name": "Fire Ball"},
    {"id": "skillicon_18_1095",  "name": "Ignition"},
    {"id": "skillicon_24_1095",  "name": "Endure Fire"},
    {"id": "skillicon_27_1095",  "name": "Fire Spear"},
    {"id": "skillicon_33_1095",  "name": "Fire Burst"},
    {"id": "skillicon_35_1095",  "name": "Fire Blast"},
    {"id": "skillicon_39_1095",  "name": "Hell Fire"},
    {"id": "skillicon_42_1095",  "name": "Fire Blade"},
    {"id": "skillicon_43_1095",  "name": "Specter Of Fire"},
    {"id": "skillicon_45_1095",  "name": "Inferno"},
    {"id": "skillicon_48_1095",  "name": "Immunity Fire"},
    {"id": "skillicon_51_1095",  "name": "Pillar Of Fire"},
    {"id": "skillicon_54_1095",  "name": "Fire Thorn"},
    {"id": "skillicon_56_1095",  "name": "Manes Of Fire"},
    {"id": "skillicon_57_1095",  "name": "Fire Impact"},
    {"id": "skillicon_60_1095",  "name": "Supernova"},
    # Ağaç 1096 (Buz)
    {"id": "skillicon_03_1096",  "name": "Freeze"},
    {"id": "skillicon_06_1096",  "name": "Resist Cold"},
    {"id": "skillicon_09_1096",  "name": "Chill"},
    {"id": "skillicon_12_1096",  "name": "Frozen Armor"},
    {"id": "skillicon_15_1096",  "name": "Ice Arrow"},
    {"id": "skillicon_18_1096",  "name": "Solid"},
    {"id": "skillicon_24_1096",  "name": "Endure Cold"},
    {"id": "skillicon_27_1096",  "name": "Ice Orb"},
    {"id": "skillicon_30_1096",  "name": "Frozen Shell"},
    {"id": "skillicon_33_1096",  "name": "Ice Burst"},
    {"id": "skillicon_35_1096",  "name": "Ice Blast"},
    {"id": "skillicon_39_1096",  "name": "Frostbite"},
    {"id": "skillicon_42_1096",  "name": "Frozen Blade"},
    {"id": "skillicon_43_1096",  "name": "Specter Of Ice"},
    {"id": "skillicon_45_1096",  "name": "Blizzard"},
    {"id": "skillicon_48_1096",  "name": "Immunity Cold"},
    {"id": "skillicon_51_1096",  "name": "Ice Comet"},
    {"id": "skillicon_54_1096",  "name": "Ice Barrier"},
    {"id": "skillicon_56_1096",  "name": "Manes Of Ice"},
    {"id": "skillicon_57_1096",  "name": "Ice Impact"},
    {"id": "skillicon_60_1096",  "name": "Frost Nova"},
    # Ağaç 1097 (Şimşek/Lightning)
    {"id": "skillicon_03_1097",  "name": "Charge"},
    {"id": "skillicon_06_1097",  "name": "Resist Lightning"},
    {"id": "skillicon_09_1097",  "name": "Counter Spell"},
    {"id": "skillicon_15_1097",  "name": "Lightning"},
    {"id": "skillicon_18_1097",  "name": "Static Hemisphere"},
    {"id": "skillicon_24_1097",  "name": "Endure Lightning"},
    {"id": "skillicon_27_1097",  "name": "Thunder"},
    {"id": "skillicon_33_1097",  "name": "Thunder Burst"},
    {"id": "skillicon_35_1097",  "name": "Thunder Blast"},
    {"id": "skillicon_39_1097",  "name": "Discharge"},
    {"id": "skillicon_42_1097",  "name": "Charged Blade"},
    {"id": "skillicon_43_1097",  "name": "Specter Of Thunder"},
    {"id": "skillicon_45_1097",  "name": "Thundercloud"},
    {"id": "skillicon_48_1097",  "name": "Immunity Lightning"},
    {"id": "skillicon_51_1097",  "name": "Static Orb"},
    {"id": "skillicon_54_1097",  "name": "Static Thorn"},
    {"id": "skillicon_56_1097",  "name": "Manes Of Thunder"},
    {"id": "skillicon_57_1097",  "name": "Thunder Impact"},
    {"id": "skillicon_60_1097",  "name": "Static Nova"},
    # Ağaç 1105-1107 (Mage İleri/70+)
    {"id": "skillicon_70_1105",  "name": "Incineration"},
    {"id": "skillicon_70_1106",  "name": "Prismatic"},
    {"id": "skillicon_70_1107",  "name": "Stun Cloud"},
    {"id": "skillicon_71_1105",  "name": "Meteor Fall"},
    {"id": "skillicon_71_1106",  "name": "Ice Storm"},
    {"id": "skillicon_71_1107",  "name": "Chain Lightning"},
    {"id": "skillicon_72_1105",  "name": "Fire Staff"},
    {"id": "skillicon_72_1106",  "name": "Ice Staff"},
    {"id": "skillicon_72_1107",  "name": "Light Staff"},
    {"id": "skillicon_73_1105",  "name": "Fire Armor"},
    {"id": "skillicon_73_1106",  "name": "Ice Armor"},
    {"id": "skillicon_73_1107",  "name": "Lightning Armor"},
    {"id": "skillicon_74_1105",  "name": "Vampiric Fire"},
    {"id": "skillicon_74_1106",  "name": "Freezing Distance"},
    {"id": "skillicon_74_1107",  "name": "Blink"},
    {"id": "skillicon_75_1105",  "name": "Igzination"},
    {"id": "skillicon_62_1107",  "name": "Light Shock"},
    # Mage genel (1030, 1090)
    {"id": "skillicon_01_1030",  "name": "Flash"},
    {"id": "skillicon_03_1030",  "name": "Shiver"},
    {"id": "skillicon_05_1030",  "name": "Flame"},
    {"id": "skillicon_07_1030",  "name": "Cold Wave"},
    {"id": "skillicon_09_1030",  "name": "Spark"},
    {"id": "skillicon_11_1030",  "name": "Magic Blade"},
    {"id": "skillicon_04_1090",  "name": "Summon Friend"},
    {"id": "skillicon_15_1090",  "name": "Mage (90-15)"},
    {"id": "skillicon_35_1090",  "name": "Escape"},
]

# ---------------------------------------------------------------------------
# PRIEST
# ---------------------------------------------------------------------------
PRIEST_SKILLS = [
    # Ağaç 1115 (Healing)
    {"id": "skillicon_03_1115",  "name": "Heal (3)"},
    {"id": "skillicon_09_1115",  "name": "Healing"},
    {"id": "skillicon_11_1115",  "name": "Collision"},
    {"id": "skillicon_12_1115",  "name": "Restore"},
    {"id": "skillicon_18_1115",  "name": "Major Healing"},
    {"id": "skillicon_20_1115",  "name": "Shuddering"},
    {"id": "skillicon_21_1115",  "name": "Major Restore"},
    {"id": "skillicon_25_1115",  "name": "Cure Curse"},
    {"id": "skillicon_27_1115",  "name": "Great Healing"},
    {"id": "skillicon_29_1115",  "name": "Blasting"},
    {"id": "skillicon_30_1115",  "name": "Great Restore"},
    {"id": "skillicon_35_1115",  "name": "Cure Disease"},
    {"id": "skillicon_36_1115",  "name": "Massive Healing"},
    {"id": "skillicon_39_1115",  "name": "Massive Restore"},
    {"id": "skillicon_42_1115",  "name": "Ruin"},
    {"id": "skillicon_45_1115",  "name": "Superior Healing"},
    {"id": "skillicon_48_1115",  "name": "Superior Restore"},
    {"id": "skillicon_51_1115",  "name": "Hellish"},
    {"id": "skillicon_54_1115",  "name": "Complete Healing"},
    {"id": "skillicon_57_1115",  "name": "Group Massive Healing"},
    {"id": "skillicon_60_1115",  "name": "Group Complete Healing"},
    {"id": "skillicon_75_1125",  "name": "Past Recovery"},
    {"id": "skillicon_80_1125",  "name": "Past Restore"},
    # Ağaç 1116 (Buff)
    {"id": "skillicon_03_1116",  "name": "Insensibility Skin"},
    {"id": "skillicon_06_1116",  "name": "Grace"},
    {"id": "skillicon_09_1116",  "name": "Resist All"},
    {"id": "skillicon_11_1116",  "name": "Wrath"},
    {"id": "skillicon_12_1116",  "name": "Insensibility Shell"},
    {"id": "skillicon_15_1116",  "name": "Brave"},
    {"id": "skillicon_20_1116",  "name": "Wield"},
    {"id": "skillicon_21_1116",  "name": "Insensibility Armor"},
    {"id": "skillicon_24_1116",  "name": "Strong"},
    {"id": "skillicon_27_1116",  "name": "Bright Mind"},
    {"id": "skillicon_29_1116",  "name": "Wildness"},
    {"id": "skillicon_30_1116",  "name": "Insensibility Shield"},
    {"id": "skillicon_33_1116",  "name": "Hardness"},
    {"id": "skillicon_36_1116",  "name": "Calm Mind"},
    {"id": "skillicon_39_1116",  "name": "Insensibility Barrier"},
    {"id": "skillicon_41_1116",  "name": "Harsh"},
    {"id": "skillicon_42_1116",  "name": "Mightness"},
    {"id": "skillicon_45_1116",  "name": "Fresh Mind"},
    {"id": "skillicon_50_1116",  "name": "Collapse"},
    {"id": "skillicon_51_1116",  "name": "Insensibility Protector"},
    {"id": "skillicon_54_1116",  "name": "Undying"},
    {"id": "skillicon_55_1116",  "name": "Heapness"},
    {"id": "skillicon_56_1116",  "name": "Greatness"},
    {"id": "skillicon_57_1116",  "name": "Massiveness"},
    {"id": "skillicon_60_1116",  "name": "Insensibility Peel"},
    {"id": "skillicon_70_1125",  "name": "Critical Restore"},
    {"id": "skillicon_75_1126",  "name": "Superioris"},
    {"id": "skillicon_76_1126",  "name": "Counter Curse"},
    {"id": "skillicon_80_1125",  "name": "Past Restore"},  # duplicate w/ heal? ok
    # Ağaç 1117 (Saldırı/Curse)
    {"id": "skillicon_00_1117",  "name": "Gate"},
    {"id": "skillicon_03_1117",  "name": "Malice"},
    {"id": "skillicon_09_1117",  "name": "Clear Mana"},
    {"id": "skillicon_12_1117",  "name": "Tilt"},
    {"id": "skillicon_21_1117",  "name": "Bloody"},
    {"id": "skillicon_24_1117",  "name": "Slow"},
    {"id": "skillicon_27_1117",  "name": "Reverse Life"},
    {"id": "skillicon_29_1117",  "name": "Eruption"},
    {"id": "skillicon_30_1117",  "name": "Sleep Wing"},
    {"id": "skillicon_33_1117",  "name": "Resurrection Of Love"},
    {"id": "skillicon_36_1117",  "name": "Sweep Mana"},
    {"id": "skillicon_39_1117",  "name": "Raving Edge"},
    {"id": "skillicon_42_1117",  "name": "Resurrection Of Grace"},
    {"id": "skillicon_45_1117",  "name": "Parasite"},
    {"id": "skillicon_50_1117",  "name": "Hades"},
    {"id": "skillicon_51_1117",  "name": "Sleep Carpet"},
    {"id": "skillicon_54_1117",  "name": "Resurrection Of Favors"},
    {"id": "skillicon_57_1117",  "name": "Torment"},
    {"id": "skillicon_60_1117",  "name": "Massive"},
    # Priest 70+
    {"id": "skillicon_70_1126",  "name": "Imposingness"},
    {"id": "skillicon_70_1127",  "name": "Subside"},
    {"id": "skillicon_71_1126",  "name": "Bless Of God"},
    {"id": "skillicon_71_1127",  "name": "Superior Parasite"},
    {"id": "skillicon_72_1126",  "name": "Massive Binder"},
    {"id": "skillicon_72_1127",  "name": "Discountis"},
    {"id": "skillicon_73_1126",  "name": "Round Insensibility"},
    {"id": "skillicon_73_1127",  "name": "Priest 73 (127)"},
    {"id": "skillicon_74_1126",  "name": "Insensibility Guard"},
    {"id": "skillicon_74_1127",  "name": "Priest 74 (127)"},
]

# ---------------------------------------------------------------------------
# ORTAK (tüm class'lara ait genel/passive skilllar)
# ---------------------------------------------------------------------------
ORTAK_SKILLS = [
    # 1010 serisi (temel genel)
    {"id": "skillicon_01_1010",  "name": "Sprint"},
    {"id": "skillicon_02_1010",  "name": "Stroke"},
    {"id": "skillicon_03_1010",  "name": "Slash"},
    {"id": "skillicon_05_1010",  "name": "Crash"},
    {"id": "skillicon_07_1010",  "name": "Defense"},
    {"id": "skillicon_09_1010",  "name": "Piercing"},
    {"id": "skillicon_10_1010",  "name": "Whipping"},
    {"id": "skillicon_15_1010",  "name": "Genel (15)"},
    {"id": "skillicon_16_1010",  "name": "Genel (16)"},
    # 1020 serisi
    {"id": "skillicon_03_1020",  "name": "Archery"},
    {"id": "skillicon_04_1020",  "name": "Archery2"},
    {"id": "skillicon_05_1020",  "name": "Stab"},
    {"id": "skillicon_07_1020",  "name": "Stab2"},
    {"id": "skillicon_10_1070",  "name": "Swift"},
    {"id": "skillicon_30_1070",  "name": "Strength Of Wolf"},
    # 1040 serisi (evrensel)
    {"id": "skillicon_01_1040",  "name": "Tiny Healing"},
    {"id": "skillicon_02_1040",  "name": "Light Strike"},
    {"id": "skillicon_04_1040",  "name": "Gain"},
    {"id": "skillicon_05_1040",  "name": "Light Healing"},
    {"id": "skillicon_06_1040",  "name": "Resist Poison"},
    {"id": "skillicon_07_1040",  "name": "Brightness"},
    {"id": "skillicon_08_1040",  "name": "Tiny Restore"},
    {"id": "skillicon_10_1040",  "name": "Light Magic Attack"},
    {"id": "skillicon_11_1040",  "name": "Light Counter"},
    {"id": "skillicon_12_1040",  "name": "Prayer Of Cronos"},
    {"id": "skillicon_13_1040",  "name": "Holy Attack"},
    {"id": "skillicon_33_1040",  "name": "Critical Light"},
    # Özel
    {"id": "skillicon_26_4900",  "name": "Özel (4900)"},
    {"id": "skillicon_55_1052",  "name": "Anger Explosion"},
    # Priest/Mage paylaşımlı buffer
    {"id": "skillicon_00_1108",  "name": "Bright Dew"},
    {"id": "skillicon_02_1108",  "name": "Absolute Power"},
    {"id": "skillicon_10_1108",  "name": "Matchless"},
    {"id": "skillicon_15_1108",  "name": "Mana Shield"},
    {"id": "skillicon_20_1108",  "name": "Instantly Magic"},
    {"id": "skillicon_25_1108",  "name": "Minor Resist"},
    {"id": "skillicon_26_1108",  "name": "Guard Summon"},
    # 1128 serisi
    {"id": "skillicon_00_1128",  "name": "Daring"},
    {"id": "skillicon_02_1128",  "name": "Judgment"},
    {"id": "skillicon_15_1128",  "name": "Helis"},
    {"id": "skillicon_20_1128",  "name": "Curse Refraction"},
    {"id": "skillicon_25_1128",  "name": "Elysian Web"},
    {"id": "skillicon_26_1128",  "name": "Özel G (26)"},
]

# ---------------------------------------------------------------------------
# Job tanımları
# ---------------------------------------------------------------------------
JOBS = {
    "warrior": {
        "label": "Warrior",
        "color": "#c0392b",
        "folder": "warrior",
        "skills": WARRIOR_SKILLS,
    },
    "mage": {
        "label": "Mage",
        "color": "#2471a3",
        "folder": "mage",
        "skills": MAGE_SKILLS,
    },
    "priest": {
        "label": "Priest",
        "color": "#1e8449",
        "folder": "priest",
        "skills": PRIEST_SKILLS,
    },
    "asas": {
        "label": "Asas",
        "color": "#7d3c98",
        "folder": "rogue",
        "skills": ASAS_SKILLS,
    },
    "okcu": {
        "label": "Okçu",
        "color": "#b7950b",
        "folder": "rogue",
        "skills": OKCU_SKILLS,
    },
    "ortak": {
        "label": "Ortak",
        "color": "#566573",
        "folder": "shared",
        "skills": ORTAK_SKILLS,
    },
}

JOB_KEYS = list(JOBS.keys())
JOB_LABELS = {k: v["label"] for k, v in JOBS.items()}

# --- hızlı arama yardımcıları ---
_SKILL_INDEX = {}   # (job_id, skill_id) -> skill dict
for _jid, _jdata in JOBS.items():
    for _s in _jdata["skills"]:
        _SKILL_INDEX[(_jid, _s["id"])] = _s


def get_skill(job_id: str, skill_id: str) -> dict | None:
    return _SKILL_INDEX.get((job_id, skill_id))


def skill_name(job_id: str, skill_id: str) -> str:
    s = get_skill(job_id, skill_id)
    return s["name"] if s else skill_id
