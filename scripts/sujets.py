"""Sujets de la version Praticien : chaque décision est classée dans un ou plusieurs sujets.

Le classement repose sur l'intitulé, la classification SOQUIJ/CanLII, les dispositions citées et,
lorsqu'ils existent, les résumés rédigés par IA. Une décision peut appartenir à plusieurs sujets.
"""
import re

# Expressions réutilisées par les sujets « Sentence – … »
PEINE = r"détermination de la peine|\bpeines?\b|sentence|\b718\b|emprisonnement imposé|amende imposée|probation"
FACAF = r"facultés affaiblies|capacités? (de conduite )?affaiblies?|conduite avec les capacités|320\.14|253\(1\)|alcoolémie|alcool au volant"
LESIONS = r"lésions corporelles|causant des lésions"
MORT = r"causant la mort|ayant causé la mort|décès"
CONDUITE = FACAF + r"|conduite dangereuse|délit de fuite|véhicule|volant|320\.1\d|\b24[49]\b|\b25[2-5]\b|collision|accident"
REFUS = r"refus (de fournir|d.obtempérer|d.obéir)|omis(sion)? de fournir|320\.15|254\(5\)|refus d.échantillon"
STUP = r"stupéfiant|drogue|cannabis|cocaïne|méthamphétamine|fentanyl|crack|héroïne|lrcdas|loi réglementant certaines drogues"

# (groupe, nom, motif, motif supplémentaire obligatoire ou None, motif d'exclusion ou None)
SUJETS = [
    # --- Charte ---
    ("Charte", "Charte 7 (silence, justice fondamentale)", r"droit au silence|art(icle|\.)\s*7\b[^—|]{0,40}charte|charte[^—|]{0,40}\bart(icle|\.)\s*7\b|principes? de justice fondamentale", None, None),
    ("Charte", "Charte 8 (fouilles, perquisitions, mandats)", r"\bart(icle|\.)\s*8\b[^—|]{0,40}charte|charte[^—|]{0,40}\bart(icle|\.)\s*8\b|fouilles?\b|perquisition|mandat de perquisition|télémandat|attente raisonnable (en matière )?de (respect de la )?vie privée|mandat\b", None, None),
    ("Charte", "Charte 9 (détention arbitraire, motifs)", r"\bart(icle|\.)\s*9\b[^—|]{0,40}charte|charte[^—|]{0,40}\bart(icle|\.)\s*9\b|détention arbitraire|arrestation arbitraire|motifs (raisonnables|probables)|arrestation sans mandat", None, None),
    ("Charte", "Charte 10a) (information des motifs)", r"10\s?a\)|informée? (promptement )?des motifs|dans les plus brefs délais", None, None),
    ("Charte", "Charte 10b) (droit à l'avocat)", r"10\s?b\)|droit (à l.|d.avoir recours à l.assistance d.un )avocat|droit à l.assistance d.un avocat|consulter un avocat|consultation (d.un|avec un|avec son) avocat|avocat de (son )?choix", None, None),
    ("Charte", "Charte 11 (délais)", r"11\s?b\)|délais? déraisonnables?|arrêt jordan|\bjordan\b|droit d.être jugé dans un délai", None, None),
    ("Charte", "Charte 12 (peine cruelle)", r"charte[^—|]{0,40}\bart(icle|\.)\s*12\b|\bart(icle|\.)\s*12 de la charte|peines? cruelles?|traitements? ou peines? cruels", None, None),
    ("Charte", "Charte 24(2) (exclusion de la preuve)", r"24\s?\(2\)|exclusion de (la |cette )?preuve|exclure la preuve|preuve (est )?exclue|\bgrant\b", None, None),

    # --- Mise en liberté ---
    ("Mise en liberté", "Enquête caution", r"mise en liberté provisoire|remise en liberté|enquête (sur la )?(mise en liberté|caution)|\b515\b|cautionnement|détention provisoire|détention avant (le )?procès", None, r"libération conditionnelle"),
    ("Mise en liberté", "Révision de la mise en liberté (520-521)", r"\b52[01]\b|révision (de la|d.une) (décision|ordonnance)[^—|]{0,40}(liberté|détention)|révision de la détention|\b525\b", None, None),
    ("Mise en liberté", "Détention", r"maintien (en|sous) détention|ordonnance de détention|détention (préventive|ordonnée|sous garde)|maintien (en|sous) garde", None, r"libération conditionnelle"),
    ("Mise en liberté", "Bris de conditions (145)", r"\b145\b|bris de conditions?|manquement (à|aux) (un |une |des |l.)?(engagement|ordonnance|conditions?|promesse)", None, None),
    ("Mise en liberté", "Engagement de ne pas troubler la paix (810)", r"\b810\b|ne pas troubler l.ordre public|engagement de garder la paix", None, None),

    # --- Interception, fouilles et enquête policière ---
    ("Interception, fouilles et enquête", "Interception (636 C.s.r. et common law)", r"interception|interpellation|contrôle routier|barrage routier|\b636\b|pouvoir (d.interception|de common law)|ladouceur", None, r"interception de communications|communications privées"),
    ("Interception, fouilles et enquête", "Détention pour fins d'enquête", r"détention (aux|pour|à des) fins d.enquête|détention investigatoire|\bmann\b", None, None),
    ("Interception, fouilles et enquête", "Soupçons raisonnables", r"soupçons? raisonnables?|motifs de soupçonner", None, None),
    ("Interception, fouilles et enquête", "Fouille incidente à l'arrestation", r"fouille (accessoire|incidente) à l.arrestation|accessoire à l.arrestation|fouille (accessoire|incidente)", None, None),
    ("Interception, fouilles et enquête", "Plain view / plain smell", r"plain view|plain smell|bien en vue|à la vue|odeur (de cannabis|de marijuana|d.alcool)", None, None),
    ("Interception, fouilles et enquête", "Écoute électronique", r"écoute électronique|communications privées|interception de communications|partie vi\b|\b18[4-6]\b", None, None),
    ("Interception, fouilles et enquête", "Informateur", r"informateur|indicateur de police|privilège de l.indicateur|source confidentielle", None, None),
    ("Interception, fouilles et enquête", "Provocation policière", r"provocation policière|piège|incitation policière|mack\b", None, None),
    ("Interception, fouilles et enquête", "Identification", r"identification|parade d.identification|identité (de l.accusé|du conducteur)|reconnaissance de l.accusé", None, None),
    ("Interception, fouilles et enquête", "ADN", r"\badn\b|substances corporelles|487\.05", None, None),
    ("Interception, fouilles et enquête", "Biens saisis", r"biens saisis|remise des biens|\b490\b|rétention des biens|restitution", None, None),
    ("Interception, fouilles et enquête", "Biens infractionnels", r"biens infractionnels|produits de la criminalité|confiscation|490\.1", None, None),
    ("Interception, fouilles et enquête", "Chaîne de possession", r"chaîne de possession|continuité de la preuve", None, None),
    ("Interception, fouilles et enquête", "Compétence territoriale", r"compétence territoriale|hors (de son )?territoire|compétence (du policier|ratione loci)", None, None),
    ("Interception, fouilles et enquête", "Délais remorqueuse (saisie du véhicule)", r"remorqu|saisie du véhicule|mise en fourrière|fourrière", None, None),

    # --- Conduite et facultés affaiblies ---
    ("Conduite et facultés affaiblies", "Facultés affaiblies (symptômes)", FACAF + r"|symptômes", None, None),
    ("Conduite et facultés affaiblies", "Garde et contrôle", r"garde (et|ou) (le )?contrôle", None, None),
    ("Conduite et facultés affaiblies", "ADA (appareil de détection approuvé)", r"appareil de détection approuvé|\bada\b|appareil de dépistage|dépistage (d.alcool|routier)", None, None),
    ("Conduite et facultés affaiblies", "Refus (ADA, échantillons)", REFUS, None, None),
    ("Conduite et facultés affaiblies", "Échantillons d'haleine", r"échantillons? d.haleine|alcootest|technicien qualifié|éthylomètre", None, None),
    ("Conduite et facultés affaiblies", "Échantillons sanguins", r"échantillons? de sang|sanguins?|prélèvement sanguin", None, None),
    ("Conduite et facultés affaiblies", "Dépistage obligatoire (320.27-320.28)", r"320\.2[78]|dépistage obligatoire|ordre (de fournir|obligatoire)", None, None),
    ("Conduite et facultés affaiblies", "Tests de sobriété normalisés (TSN)", r"tests? de sobriété|\btsn\b|épreuves? de coordination", None, None),
    ("Conduite et facultés affaiblies", "Drogue au volant (ERD)", r"évaluateur en reconnaissance|\berd\b|drogue au volant|affaiblies par (la|une) drogue|cannabis au volant|\bthc\b", None, None),
    ("Conduite et facultés affaiblies", "Conduite dangereuse", r"conduite dangereuse|320\.13|\b249\b", None, None),
    ("Conduite et facultés affaiblies", "Délit de fuite", r"délit de fuite|défaut d.arrêter|omis d.arrêter|320\.16|\b252\b", None, None),
    ("Conduite et facultés affaiblies", "Négligence criminelle", r"négligence criminelle|\b2(19|20|21)\b", None, None),
    ("Conduite et facultés affaiblies", "Conduite durant interdiction", r"conduite (durant|pendant) (une |l.)?interdiction|320\.18|malgré (une|l.)interdiction", None, None),
    ("Conduite et facultés affaiblies", "Lésions", LESIONS, None, None),
    ("Conduite et facultés affaiblies", "Causant la mort", MORT + r"|entraînant la mort|320\.1[3-6]\s?\(3\)", CONDUITE, None),

    # --- Code de la sécurité routière et procédure pénale ---
    ("Sécurité routière et procédure pénale", "Cinémomètre / photo radar", r"cinémomètre|radar|photo.?radar|laser", None, None),
    ("Sécurité routière et procédure pénale", "Cellulaire au volant", r"cellulaire|appareil (électronique )?portatif|écran d.affichage|distractions? au volant|443\.1", None, None),
    ("Sécurité routière et procédure pénale", "Excès de vitesse", r"excès de vitesse|grand excès|km/h|limite de vitesse", None, None),
    ("Sécurité routière et procédure pénale", "Points d'inaptitude et suspension (SAAQ)", r"points? d.inaptitude|suspension (du|de son) permis|révocation (du|de son) permis|\bsaaq\b|société de l.assurance automobile", None, None),
    ("Sécurité routière et procédure pénale", "Code de procédure pénale", r"code de procédure pénale|\bc\.\s?p\.\s?p\.|constat d.infraction|prescription", None, None),

    # --- Preuve ---
    ("Preuve", "Confessions", r"confessions?|aveux?|caractère libre et volontaire|oickle|règle des confessions", None, None),
    ("Preuve", "Déclarations", r"déclarations? (de l.accusé|extrajudiciaires?|vidéo|au policier)|verbalisations?", None, None),
    ("Preuve", "Ouï-dire / déclarations antérieures (KGB)", r"ouï-dire|k\.\s?g\.\s?b|déclarations? antérieures?|principe raisonné", None, None),
    ("Preuve", "Crédibilité (W.(D.))", r"crédibilité|w\.\s?\(d\.\)|fiabilité (du|des) témoignages?", None, None),
    ("Preuve", "Faits similaires / preuve de caractère", r"faits similaires|preuve de caractère|propension|mauvaise moralité", None, None),
    ("Preuve", "Voir-dire", r"voir.dire", None, None),
    ("Preuve", "Preuve vidéo et numérique", r"vidéo|caméras?|enregistrement|données (numériques|informatiques)|messages textes|textos|courriels?|réseaux sociaux|ordinateur|téléphone (cellulaire|intelligent)", None, None),
    ("Preuve", "Expert", r"\bexperts?\b|expertise", None, None),
    ("Preuve", "Communication de la preuve (Stinchcombe)", r"communication de la preuve|divulgation|stinchcombe|mcneil", None, None),
    ("Preuve", "Dossiers de tiers (O'Connor/Mills)", r"dossiers? de tiers|o.connor|\bmills\b|278\.\d|dossiers? (médicaux|thérapeutiques|privés|personnels)", None, None),
    ("Preuve", "Secret professionnel", r"secret professionnel|privilège (de l.avocat|avocat.client|du secret|relatif au litige|des communications|médical|du médecin)|communications? (privilégiées|confidentielles)|confidentialité des communications|ambulanci|paramédic|privilège", None, None),

    # --- Procédure et procès ---
    ("Procédure et procès", "Appel", r"permission d.appeler|délai d.appel|appel (de la|du|d.une) (verdict|déclaration|peine|sentence|décision|acquittement)|\bappels?\b|pourvoi", None, None),
    ("Procédure et procès", "Arrêt des procédures", r"arrêt (des|de) procédures?|arrêt des poursuites|abus de procédure", None, None),
    ("Procédure et procès", "Plaidoyers", r"plaidoyer", None, r"retrait (du|de) plaidoyer"),
    ("Procédure et procès", "Retrait de plaidoyer", r"retrait (du|de|d.un) plaidoyer|retirer (son|le|un) plaidoyer", None, None),
    ("Procédure et procès", "Enquête préliminaire", r"enquête préliminaire|renvoi à procès|\b548\b", None, None),
    ("Procédure et procès", "Jury", r"\bjury\b|\bjurés?\b|directives? au jury", None, r"jury (raisonnable|ayant reçu des directives appropriées)"),
    ("Procédure et procès", "Remise", r"\bremises?\b|ajourn|\breport(é|ée|er|s)?\b|reporter (l.audience|le procès|l.instruction)|nouvelle date|demande de remise", None, r"remise en liberté|remise des biens"),
    ("Procédure et procès", "Réouverture d'enquête", r"réouverture (de l.enquête|d.enquête|de la preuve)", None, None),
    ("Procédure et procès", "Entrave", r"entrave|\b129\b|\b139\b", None, None),
    ("Procédure et procès", "Récusation", r"récusation|crainte raisonnable de partialité", None, None),
    ("Procédure et procès", "Langue du procès (530)", r"\b530\b|langue (du procès|officielle)|procès en (anglais|français)", None, None),
    ("Procédure et procès", "Extradition", r"extradition", None, None),
    ("Procédure et procès", "LSJPA (adolescents)", r"lsjpa|adolescents?|justice pénale pour les adolescents", None, None),

    # --- Défenses ---
    ("Défenses", "Légitime défense", r"légitime défense|défense de la personne|\b34\b[^—|]{0,15}c\.\s?cr", None, None),
    ("Défenses", "Défense des biens", r"défense des biens|protection des biens|\b35\b[^—|]{0,15}c\.\s?cr", None, None),
    ("Défenses", "Nécessité", r"défense de nécessité|moyen de défense de nécessité|nécessité (comme moyen de défense|invoquée)|état de nécessité|perka", None, None),
    ("Défenses", "Contrainte", r"défense de contrainte|moyen de défense de contrainte|contrainte (morale|physique|invoquée)|\bart(icle|\.)\s*17\b[^—|]{0,15}c\.\s?cr|\bryan\b", None, None),
    ("Défenses", "Automatisme", r"automatisme|somnambulisme|état dissociatif|stone\b", None, None),
    ("Défenses", "Provocation (232)", r"\bprovocation\b(?!\s+policière)|\b232\b[^—|]{0,15}c\.\s?cr|perte de (la )?maîtrise de soi", None, None),
    ("Défenses", "Erreur de fait", r"erreur de fait|erreur (raisonnable|honnête) (quant|sur)", None, None),
    ("Défenses", "Croyance sincère au consentement (273.2)", r"croyance (sincère|honnête|erronée)[^—|](0, 40)consentement|273\.2|mesures raisonnables pour (s.assurer|vérifier)", None, None),
    ("Défenses", "Consentement", r"\bconsentement\b|consenti|combat consensuel|bagarre consensuelle|\bjobidon\b|273\.1", None, None),
    ("Défenses", "Erreur sur l'âge", r"erreur (quant à|sur) l.âge|croyance[^—|](0, 30)âge|150\.1\s?\((4|5|6)\)", None, None),
    ("Défenses", "Erreur de droit / erreur provoquée par une personne en autorité", r"erreur provoquée|erreur imputable (à|aux) (l.|une )?autorité|ignorance de la loi|\bjorgensen\b|(défense|moyen de défense) d.erreur de droit|erreur de droit (invoquée par|commise par) l.accusé", None, None),
    ("Défenses", "Apparence de droit", r"apparence de droit|colour of right|droit apparent", None, None),
    ("Défenses", "Diligence raisonnable", r"diligence raisonnable|responsabilité stricte|sault.ste.marie|erreur de fait raisonnable", None, None),
    ("Défenses", "Impossibilité d'agir", r"impossibilité (d.agir|de se conformer|de respecter|physique)|défense d.impossibilité", None, None),
    ("Défenses", "Provocation policière (piège)", r"provocation policière|\bpiège\b|incitation policière|\bmack\b", None, None),
    ("Défenses", "Abandon / renonciation à la participation", r"abandon (du projet|de l.intention|de la participation)|renonciation à (la|sa) participation|retrait de la participation|(dissocié|retiré) du projet (criminel|commun)", None, None),
    ("Défenses", "De minimis", r"de minimis", None, None),
    ("Défenses", "Autrefois acquit / convict, Kienapple", r"autrefois (acquit|convict)|kienapple|chose jugée|res judicata|double péril|condamnations? multiples|\b60[79]\b[^—|]{0,15}c\.\s?cr", None, None),
    ("Défenses", "Consommation après la conduite (320.14(5))", r"320\.14\s?\(5\)|consommation (d.alcool )?après (la conduite|avoir cessé de conduire)|consommé après", None, None),
    ("Défenses", "Défense d'Evans / bolus drinking", r"\bevans\b|bolus|consommation (rapide|juste avant)|dernier verre|alcool non absorbé", None, None),
    ("Défenses", "Intoxication / intoxication extrême", r"intoxication|ivresse|33\.1", None, None),
    ("Défenses", "Amnésie / blackout / GHB", r"amnésie|black.?out|\bghb\b|intoxication involontaire", None, None),
    ("Défenses", "Non-responsabilité criminelle (troubles mentaux)", r"non.responsab|troubles? mentaux|\b16\b[^—|]{0,15}c\.\s?cr", None, None),
    ("Défenses", "Alibi", r"\balibi\b", None, None),
    ("Défenses", "Inaptitude à subir son procès", r"inaptes? à subir|inaptitude à subir", None, None),

    # --- Infractions ---
    ("Infractions", "Armes à feu", r"armes? à feu|armes? prohibées?|arme (à autorisation restreinte|de poing)|munitions?|\b(85|86|88|91|92|95)\b[^—|]{0,10}c\.\s?cr", None, None),
    ("Infractions", "Drogue", STUP + r"|trafic|production", None, None),
    ("Infractions", "Possession", r"\bpossession\b", None, None),
    ("Infractions", "Possession conjointe", r"possession conjointe|\b4\(3\)", None, None),
    ("Infractions", "Crime organisé", r"crime organisé|organisation criminelle|gang|motards?|hells|467\.1", None, None),
    ("Infractions", "Menaces", r"menaces?|proférer|264\.1", None, None),
    ("Infractions", "Voies de fait", r"voies? de fait|\b26[5-8]\b", None, None),
    ("Infractions", "Agression sexuelle", r"agression sexuelle|\b27[1-3]\b", None, None),
    ("Infractions", "Infractions sexuelles envers les enfants", r"leurre|pornographie juvénile|contacts sexuels|incitation à des contacts|exploitation sexuelle|\b15[1-3]\b|163\.1|172\.1", None, None),
    ("Infractions", "Exhibitionnisme / actions indécentes (173-174)", r"exhibitionn|actions? indécentes?|actes? indécents?|nu dans un endroit public|nudité (en public|dans un endroit public)|exhib(é|ait|er) (ses|son) (organes|parties|sexe)|\b17[34]\b[^—|]{0,15}c\.\s?cr|(code criminel|c\.\s?cr\.)[^—|]{0,40}\b17[34]\b", None, None),
    ("Infractions", "Violence conjugale", r"violence conjugale|conjointe?\b|ex-conjoint|partenaire intime|violence familiale", None, None),
    ("Infractions", "Harcèlement criminel", r"harcèlement criminel|\b264\b(?!\.)", None, None),
    ("Infractions", "Homicide / meurtre", r"meurtre|homicide|\b2(29|31|35|36)\b", None, None),
    ("Infractions", "Vol", r"\bvols?\b|\brecel\b|\b3(22|34|54)\b[^—|]{0,15}c\.\s?cr", None, None),
    ("Infractions", "Fraude", r"fraud|\b380\b[^—|]{0,15}c\.\s?cr", None, None),
    ("Infractions", "Introduction par effraction", r"introduction par effraction|entr(é|ée|er) par effraction|\b348\b[^—|]{0,15}c\.\s?cr", None, None),
    ("Infractions", "Participation, complot, tentative", r"complicité|participation|complot|tentative|\b21\b[^—|]{0,15}c\.\s?cr|\b465\b", None, None),

    # --- Peine ---
    ("Peine", "Peine (principes)", PEINE, None, None),
    ("Peine", "Absolution", r"absolution", None, None),
    ("Peine", "Sursis", r"sursis|742\.1", None, None),
    ("Peine", "Suggestion commune (Anthony-Cook)", r"suggestion commune|recommandation conjointe|anthony.cook", None, None),
    ("Peine", "Crédit pour détention présentencielle", r"détention présentencielle|détention préventive[^—|]{0,40}crédit|crédit (de|pour) (la )?détention|719\(3", None, None),
    ("Peine", "Peine minimale obligatoire", r"peines? minimales?|minimales? obligatoires?", None, None),
    ("Peine", "Délinquants autochtones (Gladue)", r"gladue|autochtone|718\.2\s?e\)", None, None),
    ("Peine", "Délinquants dangereux", r"délinquants? dangereux|délinquants? à contrôler|\b753\b", None, None),
    ("Peine", "Ordonnances accessoires", r"interdiction de conduire|antidémarreur|ordonnance d.interdiction|\b(109|110)\b|ordonnance de non-communication|ordonnance de probation|ordonnance de prélèvement", None, None),
    ("Peine", "Sentence – conduite dangereuse", r"conduite dangereuse|320\.13", PEINE, None),
    ("Peine", "Sentence – facultés affaiblies", FACAF, PEINE, LESIONS + "|" + MORT),
    ("Peine", "Sentence – facultés affaiblies causant des lésions", FACAF, PEINE + r")(?=[\s\S]*(?:" + LESIONS + r")", None),
    ("Peine", "Sentence – facultés affaiblies causant la mort", FACAF, PEINE + r")(?=[\s\S]*(?:" + MORT + r")", None),
    ("Peine", "Sentence – délit de fuite", r"délit de fuite|défaut d.arrêter|320\.16", PEINE, None),
    ("Peine", "Sentence – possession de stupéfiants", r"possession (de|d.une substance|simple)[^—|]{0,40}(" + STUP + r")|possession simple", PEINE, r"en vue d.en faire le trafic"),
    ("Peine", "Sentence – trafic de stupéfiants", r"trafic|en vue d.en faire le trafic", PEINE, None),
    ("Peine", "Sentence – production de stupéfiants", r"production (de|d.)[^—|]{0,30}(" + STUP + r")|culture de cannabis|production illégale", PEINE, None),
    ("Peine", "Sentence – refus", REFUS, PEINE, LESIONS),
    ("Peine", "Sentence – refus causant des lésions", REFUS, PEINE + r")(?=[\s\S]*(?:" + LESIONS + r")", None),
    ("Peine", "Sentence – causant la mort", MORT, PEINE, None),
    ("Peine", "Sentence – agression sexuelle", r"agression sexuelle|contacts sexuels|exploitation sexuelle", PEINE, None),
    ("Peine", "Sentence – violence conjugale", r"violence conjugale|conjointe?\b|ex-conjoint|partenaire intime", PEINE, None),
    ("Peine", "Sentence – armes", r"armes? à feu|armes? prohibées?|munitions?", PEINE, None),
]

GROUPES = list(dict.fromkeys(g for g, *_ in SUJETS))
# empreinte de la liste des sujets : quand on la modifie, toutes les décisions sont reclassées une fois
import hashlib as _hashlib
VERSION = _hashlib.sha1(repr(SUJETS).encode()).hexdigest()[:10]
_COMPILED = [(g, n, re.compile(p, re.I), re.compile("(?:" + a + ")", re.I) if a else None, re.compile(x, re.I) if x else None)
             for g, n, p, a, x in SUJETS]


def slug(nom):
    import unicodedata
    s = unicodedata.normalize("NFD", nom.lower())
    s = re.sub(r"[̀-ͯ]", "", s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


# Mots-clés anglais des cours d'appel des autres provinces → termes français reconnus par les sujets
EN_FR = [
    (r"right to counsel|s\.\s*10\s*\(b\)", "droit à l'avocat 10b)"), (r"s\.\s*10\s*\(a\)", "10a)"),
    (r"unreasonable delay|s\.\s*11\s*\(b\)|\bJordan\b", "délais déraisonnables 11b)"),
    (r"search and seizure|\bsearch(es)?\b|warrant", "fouille perquisition mandat"), (r"s\.\s*24\s*\(2\)|exclusion of evidence|exclude[ds]? (the )?evidence", "24(2) exclusion de la preuve"),
    (r"arbitrary detention|s\.\s*9\b", "détention arbitraire"), (r"investigative detention", "détention pour fins d'enquête"),
    (r"reasonable suspicion", "soupçons raisonnables"), (r"s\.\s*7\b|right to silence|fundamental justice", "droit au silence principes de justice fondamentale"),
    (r"cruel and unusual|s\.\s*12\b", "peines cruelles"), (r"\bbail\b|judicial interim release", "mise en liberté provisoire"),
    (r"bail review|ss?\.\s*52[015]", "révision de la détention"), (r"breach of (an? )?(undertaking|release order|probation|conditions)|s\.\s*145", "bris de conditions"),
    (r"sentenc(e|ing)", "détermination de la peine"), (r"conditional sentence", "sursis 742.1"), (r"conditional discharge|absolute discharge", "absolution"),
    (r"joint submission", "suggestion commune"), (r"mandatory minimum", "peine minimale obligatoire"), (r"\bGladue\b|Indigenous offender", "gladue autochtone"),
    (r"pre-?sentence custody", "détention présentencielle crédit"), (r"dangerous offender|long-term offender", "délinquants dangereux"),
    (r"impaired|over 80|blood alcohol", "facultés affaiblies"), (r"care (or|and) control", "garde et contrôle"),
    (r"approved screening device|\bASD\b", "appareil de détection approuvé"), (r"breath samples?|breathalyzer|approved instrument", "échantillons d'haleine"),
    (r"blood samples?", "échantillons de sang"), (r"refus(al|ed|e) to (provide|comply)", "refus de fournir"),
    (r"dangerous (driving|operation)", "conduite dangereuse"), (r"fail(ure|ing)? to stop", "délit de fuite"),
    (r"criminal negligence", "négligence criminelle"), (r"causing death", "causant la mort"), (r"bodily harm", "lésions corporelles"),
    (r"confession|voluntariness", "confessions caractère libre et volontaire"), (r"hearsay|K\.?G\.?B\.?", "ouï-dire"),
    (r"credibility|W\.\s?\(D\.\)", "crédibilité"), (r"similar fact|bad character|propensity", "faits similaires"), (r"voir dire", "voir-dire"),
    (r"expert evidence|expert witness", "expert"), (r"disclosure|Stinchcombe", "communication de la preuve"), (r"third[- ]party records|O'Connor|Mills", "dossiers de tiers"),
    (r"privilege", "secret professionnel"), (r"alibi", "alibi"), (r"stay of proceedings|abuse of process", "arrêt des procédures"),
    (r"guilty plea|plea", "plaidoyer"), (r"preliminary inquiry", "enquête préliminaire"), (r"\bjury\b|jury charge", "jury"),
    (r"adjournment", "ajournement"), (r"recusal|reasonable apprehension of bias", "récusation"), (r"extradition", "extradition"),
    (r"Youth Criminal Justice|young person", "LSJPA adolescents"), (r"self-defen[cs]e|defence of (the )?person", "légitime défense"),
    (r"defence of property", "défense des biens"), (r"necessity", "défense de nécessité"), (r"duress", "défense de contrainte"),
    (r"automatism", "automatisme"), (r"provocation", "provocation"), (r"mistake of fact", "erreur de fait"),
    (r"honest but mistaken belief|reasonable steps to ascertain", "croyance sincère mais erronée au consentement"), (r"\bconsent\b", "consentement"),
    (r"mistake of law|officially induced error", "erreur provoquée"), (r"colour of right", "apparence de droit"), (r"due diligence|strict liability", "diligence raisonnable"),
    (r"entrapment", "provocation policière"), (r"intoxication", "intoxication"), (r"not criminally responsible|mental disorder", "troubles mentaux non-responsabilité"),
    (r"unfit to stand trial", "inaptitude à subir"), (r"firearms?|prohibited weapon|restricted weapon", "armes à feu"),
    (r"drugs?|cocaine|fentanyl|methamphetamine|cannabis|CDSA|Controlled Drugs", "drogue stupéfiant"), (r"traffick", "trafic"),
    (r"\bpossession\b", "possession"), (r"organized crime|criminal organization", "organisation criminelle"), (r"uttering threats|\bthreats?\b", "menaces"),
    (r"\bassault\b", "voies de fait"), (r"sexual assault", "agression sexuelle"), (r"sexual interference|invitation to sexual touching|luring|child pornography|sexual exploitation", "contacts sexuels leurre pornographie juvénile"),
    (r"indecent act|exposure", "action indécente"), (r"intimate partner|domestic violence", "violence conjugale"), (r"criminal harassment", "harcèlement criminel"),
    (r"murder|manslaughter|homicide", "meurtre homicide"), (r"\btheft\b", "vol"), (r"fraud", "fraude"), (r"break and enter", "introduction par effraction"),
    (r"conspiracy|attempt|party to|aiding|abetting", "complot tentative participation"), (r"wiretap|intercept(ed|ion) of (private )?communications|Part VI", "écoute électronique"),
    (r"informer privilege|confidential informant", "informateur"), (r"identification", "identification"), (r"\bDNA\b", "adn"),
    (r"chain of custody|continuity", "chaîne de possession"), (r"forfeiture|proceeds of crime|offence-related property", "biens infractionnels confiscation"),
    (r"peace bond|s\.\s*810", "engagement de ne pas troubler l'ordre public"), (r"ancillary order|weapons prohibition|DNA order|driving prohibition", "ordonnance d'interdiction"),
]
_EN_FR = [(re.compile(a, re.I), b) for a, b in EN_FR]


def texte(item):
    champs = ("titre", "source_resume", "questions", "faits", "motifs", "resultat", "dispositions", "resume")
    t = " — ".join(str(item.get(k, "")) for k in champs if item.get(k))
    if item.get("hors_qc"):  # mots-clés anglais : on ajoute les termes français correspondants
        t += " — " + " — ".join(fr for rx, fr in _EN_FR if rx.search(t))
    return t


def classer(item, extra=""):
    """Liste des sujets d'une décision (extra : classification des décisions antérieures du même dossier)."""
    t = texte(item) + (" — " + extra if extra else "")
    out = []
    for groupe, nom, rx, avec, sauf in _COMPILED:
        if rx.search(t) and (avec is None or avec.search(t)) and not (sauf and sauf.search(t)):
            out.append(nom)
    if (item.get("tribunal") in ("Cour d'appel du Québec", "Cour suprême du Canada") or item.get("hors_qc")) and "Appel" not in out:
        out.append("Appel")
    return out


def noms():
    """Numéro de chaque sujet (fiches abrégées de la version Praticien)."""
    return {nom: k for k, (_, nom, *_r) in enumerate(SUJETS)}


def catalogue(items):
    """Structure des sujets pour le site : nombre de décisions par sujet, par année, et tribunaux présents."""
    n, ans, trib, nq, ansq = {}, {}, {}, {}, {}
    for i in items:
        y = (i.get("date") or i.get("trouve_le") or "0000")[:4]
        for s in i.get("sujets", []):
            n[s] = n.get(s, 0) + 1
            ans.setdefault(s, {})[y] = ans.setdefault(s, {}).get(y, 0) + 1
            if not i.get("hors_qc"):  # sans les cours d'appel des autres provinces (affichage par défaut)
                nq[s] = nq.get(s, 0) + 1
                ansq.setdefault(s, {})[y] = ansq.setdefault(s, {}).get(y, 0) + 1
            if i.get("tribunal"):
                trib.setdefault(s, set()).add(i["tribunal"])
    return {"groupes": [{"nom": g, "sujets": [{"nom": nom, "id": k, "slug": slug(nom), "n": n.get(nom, 0),
                                               "ans": dict(sorted(ans.get(nom, {}).items(), reverse=True)),
                                               "nq": nq.get(nom, 0), "ansq": dict(sorted(ansq.get(nom, {}).items(), reverse=True)),
                                               "tb": sorted(trib.get(nom, ()))}
                                              for k, (gg, nom, *_r) in enumerate(SUJETS) if gg == g]} for g in GROUPES]}
