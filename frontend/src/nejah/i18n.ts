export type Langue = "fr" | "ar" | "en";

export const LANGUES: { code: Langue; libelle: string; voix: string }[] = [
  { code: "fr", libelle: "FR", voix: "fr-FR" },
  { code: "ar", libelle: "ع", voix: "ar-TN" },
  { code: "en", libelle: "EN", voix: "en-US" },
];

type Textes = {
  titre: string;
  sousTitre: string;
  bienvenue: string;
  bienvenueDetail: string;
  placeholder: string;
  envoyer: string;
  nouvelle: string;
  assistants: string;
  essayer: string;
  reflechit: string;
  confidentiel: string;
  confidentielAide: string;
  moteurLocal: string;
  moteurCloud: string;
  moteurAucun: string;
  micro: string;
  microNonSupporte: string;
  ecouter: string;
  erreur: string;
  aVerifier: string;
  formule: string;
  projet: string;
  menu: string;
  suite: string;
  recommandation: string;
  demander: string;
};

export const T: Record<Langue, Textes> = {
  fr: {
    titre: "Nejah",
    sousTitre: "Assistant IA du cycle de vie des marchés publics",
    bienvenue: "Bonjour, je suis Nejah",
    bienvenueDetail:
      "Je vous accompagne de la programmation au règlement définitif, dans le respect du décret n° 2014-1039. Chaque chiffre que je donne est calculé et sourcé.",
    placeholder: "Posez votre question en français, en arabe, en anglais ou en tunsi…",
    envoyer: "Envoyer",
    nouvelle: "Nouvelle conversation",
    assistants: "Mes assistants",
    essayer: "Essayer",
    reflechit: "Nejah analyse votre demande…",
    confidentiel: "Mode confidentiel",
    confidentielAide: "Traitement 100 % local : aucune donnée ne quitte le serveur de l'AFI.",
    moteurLocal: "Traité en local",
    moteurCloud: "IA en ligne",
    moteurAucun: "Mode secours",
    micro: "Dicter",
    microNonSupporte: "La dictée vocale n'est pas prise en charge par ce navigateur.",
    ecouter: "Écouter",
    erreur: "Impossible de joindre Nejah. Vérifiez que le serveur est démarré.",
    aVerifier: "À vérifier / valider",
    formule: "Détail du calcul",
    projet: "Projet à valider — Nejah assiste, il ne décide pas.",
    menu: "Menu",
    suite: "Étapes suivantes", recommandation: "Recommandation", demander: "Demander à Nejah",
  },
  ar: {
    titre: "نجاح",
    sousTitre: "مساعد ذكي لدورة حياة الصفقات العمومية",
    bienvenue: "مرحبا، أنا نجاح",
    bienvenueDetail:
      "أرافقكم من البرمجة إلى الخلاص النهائي، طبقا للأمر عدد 1039 لسنة 2014. كل رقم أقدّمه محسوب ومرفق بمصدره.",
    placeholder: "اطرح سؤالك بالعربية أو بالفرنسية أو بالإنجليزية أو بالتونسي…",
    envoyer: "إرسال",
    nouvelle: "محادثة جديدة",
    assistants: "مساعداتي",
    essayer: "جرّب",
    reflechit: "نجاح يحلّل طلبك…",
    confidentiel: "الوضع السري",
    confidentielAide: "معالجة محلية بالكامل: لا تغادر أي معطيات خادم الوكالة.",
    moteurLocal: "معالجة محلية",
    moteurCloud: "ذكاء اصطناعي عبر الإنترنت",
    moteurAucun: "وضع الطوارئ",
    micro: "إملاء",
    microNonSupporte: "الإملاء الصوتي غير مدعوم في هذا المتصفح.",
    ecouter: "استمع",
    erreur: "تعذّر الاتصال بنجاح. تأكد من تشغيل الخادم.",
    aVerifier: "للتثبت والمصادقة",
    formule: "تفاصيل الحساب",
    projet: "مشروع يخضع للمصادقة — نجاح يساعد ولا يقرّر.",
    menu: "القائمة",
    suite: "الخطوات القادمة", recommandation: "توصية", demander: "اسأل نجاح",
  },
  en: {
    titre: "Nejah",
    sousTitre: "AI assistant for the public procurement lifecycle",
    bienvenue: "Hello, I'm Nejah",
    bienvenueDetail:
      "I support you from planning to final settlement, in line with Decree No. 2014-1039. Every figure I give is computed and sourced.",
    placeholder: "Ask in French, Arabic, English or Tunisian…",
    envoyer: "Send",
    nouvelle: "New conversation",
    assistants: "My assistants",
    essayer: "Try",
    reflechit: "Nejah is analysing your request…",
    confidentiel: "Confidential mode",
    confidentielAide: "100% local processing: no data leaves AFI's server.",
    moteurLocal: "Processed locally",
    moteurCloud: "Online AI",
    moteurAucun: "Fallback mode",
    micro: "Dictate",
    microNonSupporte: "Voice dictation is not supported by this browser.",
    ecouter: "Listen",
    erreur: "Cannot reach Nejah. Check that the server is running.",
    aVerifier: "To be checked / validated",
    formule: "Calculation details",
    projet: "Draft for validation — Nejah assists, it does not decide.",
    menu: "Menu",
    suite: "Next steps", recommandation: "Recommendation", demander: "Ask Nejah",
  },
};

// Noms des assistants par langue (le français vient de config/assistants.yaml côté serveur).
export const NOMS_ASSISTANTS: Record<string, Partial<Record<Langue, { nom: string; description: string }>>> = {
  passation: {
    ar: { nom: "مساعد إبرام الصفقات", description: "البرمجة، اختيار الإجراء، إعداد الملفات، فتح العروض وتقييمها." },
    en: { nom: "Procurement Assistant", description: "Planning, procedure choice, tender files, bid opening and evaluation." },
  },
  execution: {
    ar: { nom: "مساعد متابعة التنفيذ", description: "الأذون الإدارية، الآجال التعاقدية، التقدم المادي والمالي، الكشوفات، غرامات التأخير، القبول." },
    en: { nom: "Execution Follow-up Assistant", description: "Service orders, contractual deadlines, physical and financial progress, payments, penalties, acceptance." },
  },
  direction_generale: {
    ar: { nom: "مساعد الإدارة العامة", description: "رؤية شاملة للمحفظة، مؤشرات، صفقات حرجة، ملخصات ودعم القرار." },
    en: { nom: "General Management Assistant", description: "Portfolio overview, indicators, critical contracts, summaries and decision support." },
  },
};

// Libellés des cartes de justification.
export const CARTES: Record<Langue, Record<string, string>> = {
  fr: {
    procedure_simplifiee: "Procédure simplifiée", au_dessus: "Appel d'offres", sous_le_seuil: "Sous le seuil de l'art. 50",
    avancementTitre: "Avancement / délai consommé", ecart: "Écart", pts: "pts", avancement: "Avancement physique",
    delai: "Délai consommé", projection: "Durée projetée", retardProjete: "jours de retard projetés",
    conforme: "conforme", vigilance: "vigilance", critique: "critique",
    critiquesTitre: "Marchés à risque", analyses: "marchés et lots analysés", enJeu: "en jeu",
    penalites: "Pénalités de retard", parJour: "/ jour", plafond: "Plafond 5 %", joursRetenus: "j retenus", max: "max",
  },
  ar: {
    procedure_simplifiee: "إجراءات مبسطة", au_dessus: "طلب عروض", sous_le_seuil: "دون سقف الفصل 50",
    avancementTitre: "نسبة التقدم / الأجل المستهلك", ecart: "الفارق", pts: "نقطة", avancement: "التقدم المادي",
    delai: "الأجل المستهلك", projection: "المدة المتوقعة", retardProjete: "يوم تأخير متوقع",
    conforme: "مطابق", vigilance: "يقظة", critique: "حرج",
    critiquesTitre: "الصفقات المعرضة للخطر", analyses: "صفقة وقسط تم تحليلها", enJeu: "معنية",
    penalites: "غرامات التأخير", parJour: "/ يوم", plafond: "سقف 5%", joursRetenus: "يوم محتسب", max: "أقصى",
  },
  en: {
    procedure_simplifiee: "Simplified procedure", au_dessus: "Call for tenders", sous_le_seuil: "Below Art. 50 threshold",
    avancementTitre: "Progress / time consumed", ecart: "Gap", pts: "pts", avancement: "Physical progress",
    delai: "Time consumed", projection: "Projected duration", retardProjete: "days of projected delay",
    conforme: "on track", vigilance: "watch", critique: "critical",
    critiquesTitre: "Contracts at risk", analyses: "contracts and lots analysed", enJeu: "at stake",
    penalites: "Late penalties", parJour: "/ day", plafond: "5% cap", joursRetenus: "days counted", max: "max",
  },
};

// Exemples de questions, repris de la grille d'évaluation du jury.
export const EXEMPLES: Record<string, Record<Langue, string[]>> = {
  passation: {
    fr: ["L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché.",
         "Quelle commission est compétente pour un marché de travaux de 350 000 DT TTC ?"],
    ar: ["الوكالة تحب تشري 50 حاسوب. عاوني باش نحضّر الصفقة.",
         "ما هي اللجنة المختصة لصفقة أشغال بقيمة 350 ألف دينار؟"],
    en: ["AFI wants to buy 50 computers. Help me prepare this procurement.",
         "Which committee is competent for a 350,000 TND works contract?"],
  },
  execution: {
    fr: ["Le marché est réalisé à 40 %, alors que 65 % du délai contractuel est écoulé. Analyse la situation.",
         "Calcule les pénalités : marché de 1 200 000 DT HT, taux 1/1000, 75 jours de retard."],
    ar: ["الصفقة منجزة بنسبة 40% و65% من الأجل التعاقدي انقضى. حلّل الوضعية.",
         "احسب غرامات التأخير: صفقة بمليون و200 ألف دينار دون أداءات، نسبة 1/1000، 75 يوم تأخير."],
    en: ["The contract is 40% complete while 65% of the contractual time has elapsed. Analyse the situation.",
         "Compute late penalties: 1,200,000 TND excl. VAT, rate 1/1000, 75 days late."],
  },
  direction_generale: {
    fr: ["Présente les marchés les plus critiques et prépare une synthèse pour la Direction Générale.",
         "La réception définitive a eu lieu le 15/09/2026 : quelles échéances pour le règlement définitif ?"],
    ar: ["قدّم الصفقات الأكثر حرجا وحضّر ملخصا للإدارة العامة.",
         "تم القبول النهائي يوم 15/09/2026: ما هي آجال الخلاص النهائي؟"],
    en: ["Show the most critical contracts and prepare a summary for General Management.",
         "Final acceptance took place on 15/09/2026: what are the deadlines for final settlement?"],
  },
};

// Tableau de bord Direction Générale
export const DG: Record<Langue, Record<string, string>> = {
  fr: {
    onglet: "Tableau de bord DG", ongletChat: "Conversation", titre: "Pilotage des marchés — Direction Générale",
    au: "Situation au", synthese: "Synthèse par Nejah", marches: "Marchés et lots", critiques: "Critiques",
    vigilance: "Vigilance", approuve: "Montant approuvé par le CA", infructuosite: "Taux d'infructuosité",
    delaiPub: "Délai moyen insertion → ouverture", delaiEval: "Délai moyen d'évaluation", jours: "j",
    pipeline: "Où en sont les marchés ?", pipelineAide: "Nombre de marchés et lots par phase du cycle de vie",
    liste: "Marchés", tous: "Tous", rechercher: "Rechercher une référence, un objet, un titulaire…",
    niveau: "Niveau", reference: "Référence", objet: "Objet", phase: "Phase", titulaire: "Titulaire",
    montant: "Montant (DT)", alerte: "Alerte principale", aucune: "Aucune alerte", conforme: "Conforme",
    critique: "Critique", info: "Information", fermer: "Fermer", echeances: "Validité des offres",
    alertes: "Alertes", source: "Source", mode: "Mode de passation", ouverture: "Ouverture des offres",
    ca: "Décision du CA", duree: "Délai contractuel", situation: "Situation (suivi AFI)",
    chargement: "Chargement des données…", erreur: "Base des marchés inaccessible : vérifiez Docker et l'API.",
    questionSynthese: "Présente les marchés les plus critiques et prépare une synthèse pour la Direction Générale.",
    aujourdhui: "aujourd'hui",
    demo: "DÉMO", demoAide: "Donnée fictive de démonstration, exclue des montants réels", dont: "dont", fictifs: "fictifs",
  },
  ar: {
    onglet: "لوحة قيادة الإدارة العامة", ongletChat: "المحادثة", titre: "قيادة الصفقات — الإدارة العامة",
    au: "الوضعية بتاريخ", synthese: "ملخص من نجاح", marches: "صفقات وأقساط", critiques: "حرجة",
    vigilance: "يقظة", approuve: "المبلغ المصادق عليه من مجلس الإدارة", infructuosite: "نسبة عدم الإثمار",
    delaiPub: "معدل الأجل من النشر إلى الفتح", delaiEval: "معدل أجل التقييم", jours: "يوم",
    pipeline: "أين وصلت الصفقات؟", pipelineAide: "عدد الصفقات والأقساط حسب مرحلة دورة الحياة",
    liste: "الصفقات", tous: "الكل", rechercher: "ابحث عن مرجع أو موضوع أو صاحب صفقة…",
    niveau: "المستوى", reference: "المرجع", objet: "الموضوع", phase: "المرحلة", titulaire: "صاحب الصفقة",
    montant: "المبلغ (د)", alerte: "التنبيه الرئيسي", aucune: "لا تنبيه", conforme: "مطابق",
    critique: "حرج", info: "معلومة", fermer: "إغلاق", echeances: "صلوحية العروض",
    alertes: "التنبيهات", source: "المصدر", mode: "طريقة الإبرام", ouverture: "فتح العروض",
    ca: "قرار مجلس الإدارة", duree: "الأجل التعاقدي", situation: "الوضعية (متابعة الوكالة)",
    chargement: "جاري تحميل المعطيات…", erreur: "تعذر الوصول إلى قاعدة الصفقات.",
    questionSynthese: "قدّم الصفقات الأكثر حرجا وحضّر ملخصا للإدارة العامة.",
    aujourdhui: "اليوم",
    demo: "تجريبي", demoAide: "معطى وهمي للعرض، غير محتسب في المبالغ الحقيقية", dont: "منها", fictifs: "وهمية",
  },
  en: {
    onglet: "GM dashboard", ongletChat: "Conversation", titre: "Procurement steering — General Management",
    au: "Status as of", synthese: "Summary by Nejah", marches: "Contracts and lots", critiques: "Critical",
    vigilance: "Watch", approuve: "Amount approved by the Board", infructuosite: "Unsuccessful rate",
    delaiPub: "Avg. time publication → opening", delaiEval: "Avg. evaluation time", jours: "d",
    pipeline: "Where do contracts stand?", pipelineAide: "Number of contracts and lots per lifecycle phase",
    liste: "Contracts", tous: "All", rechercher: "Search a reference, subject, contractor…",
    niveau: "Level", reference: "Reference", objet: "Subject", phase: "Phase", titulaire: "Contractor",
    montant: "Amount (TND)", alerte: "Main alert", aucune: "No alert", conforme: "On track",
    critique: "Critical", info: "Info", fermer: "Close", echeances: "Bid validity",
    alertes: "Alerts", source: "Source", mode: "Procurement method", ouverture: "Bid opening",
    ca: "Board decision", duree: "Contract duration", situation: "Status (AFI tracking)",
    chargement: "Loading data…", erreur: "Contracts database unreachable: check Docker and the API.",
    questionSynthese: "Show the most critical contracts and prepare a summary for General Management.",
    aujourdhui: "today",
    demo: "DEMO", demoAide: "Fictitious demonstration data, excluded from real amounts", dont: "incl.", fictifs: "fictitious",
  },
};

export const EXEC: Record<Langue, Record<string, string>> = {
  fr: {
    titre: "Suivi d'exécution", commencement: "Ordre de service de commencement", fin: "Fin contractuelle",
    suspendus: "jours de suspension", delai: "Délai consommé", avancement: "Avancement physique", financier: "Avancement financier",
    retard: "Retard", penalites: "Pénalités indicatives", os: "Ordres de service", decomptes: "Décomptes",
    receptions: "Réceptions", situation: "Situation du", commencement_t: "Commencement", arret: "Arrêt", reprise: "Reprise",
    provisoire: "Provisoire", definitive: "Définitive", depot: "Dépôt", constatation: "Constatation", mandatement: "Mandatement",
    paiement: "Paiement", jours: "j", validation: "À valider par le service habilité : Nejah ne décide pas de l'application des pénalités.",
  },
  ar: {
    titre: "متابعة التنفيذ", commencement: "الإذن بالشروع", fin: "نهاية الأجل التعاقدي",
    suspendus: "أيام توقف", delai: "الأجل المستهلك", avancement: "التقدم المادي", financier: "التقدم المالي",
    retard: "التأخير", penalites: "غرامات تأخير تقديرية", os: "الأذون الإدارية", decomptes: "الكشوفات",
    receptions: "القبول", situation: "وضعية", commencement_t: "شروع", arret: "إيقاف", reprise: "استئناف",
    provisoire: "وقتي", definitive: "نهائي", depot: "إيداع", constatation: "معاينة", mandatement: "إذن بالدفع",
    paiement: "خلاص", jours: "يوم", validation: "تخضع لمصادقة المصلحة المختصة: نجاح لا يقرر تطبيق الغرامات.",
  },
  en: {
    titre: "Execution follow-up", commencement: "Start order", fin: "Contractual end",
    suspendus: "days suspended", delai: "Time consumed", avancement: "Physical progress", financier: "Financial progress",
    retard: "Delay", penalites: "Indicative penalties", os: "Service orders", decomptes: "Payment statements",
    receptions: "Acceptance", situation: "Status on", commencement_t: "Start", arret: "Stop", reprise: "Resume",
    provisoire: "Provisional", definitive: "Final", depot: "Filed", constatation: "Certified", mandatement: "Payment order",
    paiement: "Paid", jours: "d", validation: "To be validated by the authorised department: Nejah does not decide on penalties.",
  },
};
