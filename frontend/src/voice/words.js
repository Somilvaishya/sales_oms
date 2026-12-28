// Words of a shop counter, in Hindi and English, in both scripts.
const list = (text) => text.trim().split(/\s+/);

const NUMBERS = {};
const HINDI = list(`एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस
इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस
इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ
इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी
इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे`);
HINDI.forEach((word, i) => (NUMBERS[word] = i + 1));
const more = (text) => {
  for (const pair of list(text)) {
    const [word, n] = pair.split("=");
    NUMBERS[word] = Number(n);
  }
};
more(`पाँच=5 छः=6 छे=6 पन्द्रह=15 उन्निस=19 बाइस=22 तेइस=23 सत्ताइस=27 अठ्ठाईस=28 अठाईस=28 डेढ़=1.5 डेढ=1.5 ढाई=2.5 आधा=0.5
वन=1 टू=2 थ्री=3 फोर=4 फाइव=5 सिक्स=6 सेवन=7 एट=8 नाइन=9 टेन=10 ट्वेल्व=12 फिफ्टीन=15 ट्वेंटी=20 थर्टी=30 फोर्टी=40 फिफ्टी=50 सिक्सटी=60
ek=1 do=2 teen=3 tin=3 char=4 chaar=4 paanch=5 panch=5 chhe=6 chhah=6 cheh=6 che=6 saat=7 sat=7 aath=8 aat=8 nau=9 das=10 dus=10 gyarah=11 barah=12
baarah=12 terah=13 chaudah=14 pandrah=15 solah=16 satrah=17 atharah=18 unnis=19 bees=20 bis=20 ikkis=21 bais=22 teis=23 chaubis=24 chaubees=24
pachis=25 pachchis=25 chhabbis=26 sattais=27 atthais=28 untis=29 tees=30 tis=30 paintis=35 chhattis=36 chalis=40 chaalis=40 paintalis=45
adtalis=48 pachas=50 puchas=50 pachaas=50 saath=60 sattar=70 pachattar=75 assi=80 nabbe=90 dedh=1.5 dhai=2.5 aadha=0.5
one=1 two=2 three=3 four=4 five=5 six=6 seven=7 eight=8 nine=9 ten=10 eleven=11 twelve=12 thirteen=13 fourteen=14 fifteen=15 sixteen=16
seventeen=17 eighteen=18 nineteen=19 twenty=20 thirty=30 forty=40 fifty=50 sixty=60 seventy=70 eighty=80 ninety=90 half=0.5`);
export { NUMBERS };

export const TIMES = {
  सौ: 100, sau: 100, hundred: 100, हंड्रेड: 100, हज़ार: 1000, हजार: 1000, hazaar: 1000, hazar: 1000, thousand: 1000,
  दर्जन: 12, डज़न: 12, डजन: 12, darjan: 12, dozen: 12, dozens: 12,
};

// Spoken unit -> what the unit is called on items.
const units = (names, words) => list(words).map((word) => [word, names]);
export const UNITS = Object.fromEntries([
  ...units(["nos", "no", "pcs", "pc", "piece", "pieces", "unit", "each"], "nos piece pieces pcs pc nag peece pis पीस पेस पेज नग नंग पिस अदद unit units"),
  ...units(["box", "boxes", "carton", "ctn", "case", "peti"], "box boxes peti petti dabba dabbe carton cartons case बॉक्स बाक्स बक्सा पेटी पेटियां डिब्बा डिब्बे कार्टन कार्टून"),
  ...units(["pack", "packet", "pkt", "packs"], "packet packets pkt पैकेट"),
  ...units(["bag", "bags", "bora"], "bag bags bora bori बैग बोरा बोरी"),
  ...units(["set", "sets"], "set sets सेट"),
  ...units(["kg", "kgs", "kilogram"], "kg kilo kgs किलो केजी"),
]);

// "100 gram", "18 inch": part of an item's name, not a quantity.
export const SIZES = Object.fromEntries([
  ...units("g", "g gm gms gram grams ग्राम जीएम"),
  ...units("ml", "ml एमएल मिली"),
  ...units("l", "l ltr litre liter litres लीटर"),
  ...units("inch", "inch inches in इंच"),
  ...units("cm", "cm सेमी"),
]);

// Another name for a word of an item.
export const SAME = {};
for (const [name, words] of Object.entries({
  pink: "gulabi गुलाबी", yellow: "peela pila peeli पीला पीली पीले", green: "hara hari haraa हरा हरी हरे", blue: "neela nila neeli नीला नीली नीले",
  red: "lal laal लाल", white: "safed safaid सफेद सफ़ेद", black: "kala kaala काला काली काले", orange: "narangi kesari नारंगी केसरी", purple: "baingani jamuni बैंगनी जामुनी",
  large: "bada badi bade बड़ा बड़ी बड़े big", small: "chhota chota chhoti choti छोटा छोटी छोटे", medium: "beech बीच",
  balloon: "gubbara gubbare गुब्बारा गुब्बारे", water: "pani paani पानी", gun: "bandook banduk बंदूक", colour: "rang color रंग",
}))
  for (const word of list(words)) SAME[word] = name;

// Too common in talk to name an item alone; next to an item they are its delivery remark.
export const WEAK = new Set(
  list(`pink yellow green blue red white black orange purple brown golden silver colour color shade mix mixed light dark large small medium pack`),
);
export const REMARK = new Set(
  list(`only assorted alag matching same urgent without plain multicolour multi different सिर्फ केवल मिक्स अलग हल्का हल्की गहरा गहरी halka gehra sirf बिना अर्जेंट ओनली`),
);

// "4 colour", "do shade": how many kinds, not how many pieces.
export const KINDS = new Set(list(`colour color colours colors shade shades design designs variety type types रंग रंगों कलर कलर्स शेड डिज़ाइन डिजाइन वैरायटी टाइप rang rangon`));
// Everything said after this is the remark, whatever it is.
export const NOTE = /(?:^|\s)(?:remarks?|rimarks?|note|रिमार्क्स?|रीमार्क्स?|रेमार्क्स?|नोट)(?=\s|[:,-]|$)[\s:,-]*/iu;
// "remark daal do ki ...": the order to write it, not part of the remark.
export const WRITE = {
  before: new Set(list(`mein me bhi yeh ye hai में भी यह ये है`)),
  verb: new Set(list(`daal dal daalo dalo daalna dalna likh likho likhna laga lagao rakh rakho add write put डाल डालो डालना दाल दालो लिख लिखो लिखना लगा लगाओ रख रखो ऐड एड`)),
  after: new Set(list(`do de dena dedo dijiye kar karo karna kardo lo दो दे देना दीजिए कर करो करना लो`)),
  that: new Set(list(`ki ke that कि की के`)),
};
// A remark that stops on one of these goes on after the pause.
export const GOES_ON = new Set(list(`ki ke ka ko par per pe aur and se कि की के का को पर पे और से`));

// ---- discount. A number is one only with "percent" after it, or when "discount" leaves no other meaning for it.
export const PERCENT = new Set(list(`% percent percentage pratishat fisadi feesadi takka परसेंट पर्सेंट प्रतिशत फीसदी फ़ीसदी टका`));
export const DISCOUNT = new Set(list(`discount disc discounts chhoot chhut chhoot chhutt choot छूट डिस्काउंट डिसकाउंट डिस्काउन्ट`));
// After a percentage or an amount these say "off" too.
export const OFF = new Set(list(`off of kam kum less minus ऑफ ऑफ़ कम लेस माइनस`));
export const MONEY = new Set(list(`rupaye rupay rupaiye rupees rupee rupaya rupiya rupya rs inr ₹ रुपये रुपए रुपया रूपये रूपए रुपैया रुपयों रुपे`));
export const TAX = new Set(list(`gst tax cgst sgst igst जीएसटी टैक्स`));
export const ALL = new Set(list(`sab sabhi sabhee sabko sabpe saare sare saara sara poore pure poora pura all total har every सब सभी सबको सबपे सारे सारा पूरे पूरा टोटल हर ऑल`));
export const WHOLE = new Set(list(`order bill item items maal saman lines ऑर्डर आर्डर बिल आइटम माल सामान`)); // "poore order pe"
export const JOIN = new Set(list(`pe par per ka ki ke ko mein me flat extra special upar का की के को पे पर में ऊपर फ्लैट एक्स्ट्रा`));
export const GIVE = new Set(list(`kar karo kardo karna kardijiye de dena dedo dijiye do laga lagao lagana lagado rakho rakhna chahiye कर करो कर दो करना दे देना दीजिए दो लगा लगाओ लगाना रखो रखना चाहिए`));

export const REMOVE = new Set(list(`hata hatao hatado hatana remove delete cancel nikal nikalo हटा हटाओ हटाना हटाइए निकाल निकालो कैंसिल कैंसल रिमूव डिलीट`));
export const SET = new Set(list(`kar karo kardo karna kardijiye change badal badlo instead कर करो करना करिए कीजिए बदल बदलो चेंज`));
export const ADD = new Set(list(`aur extra more another और एक्स्ट्रा एडिशनल`));

export const FILLER = new Set(
  list(`the a an of and please i want need give me us for to in is it ok okay yes ha haan han ji bhai bhaiya sir madam achha accha theek thik hai hain
ka ki ke ko se mein me memin mai bhi toh wala wali wale dena dijiye dedo de likh likho likhna lagao laga rakho rakh chahiye bhejo bhej dal dalo daal
का की के को से में भी तो जी हां हाँ भाई भैया सर मैडम अच्छा ठीक है हैं हो वाला वाली वाले देना दीजिए दे लिख लिखो लिखना लगाओ लगा रखो रख चाहिए
भेजो भेज डाल डालो मुझे हमें हमको ये यह वो वह ऑफ एंड प्लीज ओके`),
);
export const VERB = new Set(list(`kar de hata bata likh laga rakh bhej nikal dal daal badal कर दे हटा बता लिख लगा रख भेज निकाल डाल बदल`));
