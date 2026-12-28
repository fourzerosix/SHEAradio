"""Something interesting for the corner of the screen: about the place on the air, the sky over it, radio, and huskies."""
from __future__ import annotations

import math
import random

from .geo import RAD, distance_km, sun_position

RADIO = """Radio waves travel at the speed of light: seven times around the Earth in one second.
AM signals travel farther at night, because the lowest layer of the ionosphere fades away after sunset.
In 1901 Guglielmo Marconi reported hearing the letter S in Newfoundland, sent in Morse code from Cornwall, England.
FM radio was patented by Edwin Howard Armstrong in 1933.
KDKA in Pittsburgh broadcast the results of the 1920 US presidential election.
Some of the static between stations is left over from the Big Bang.
Lightning makes radio waves. Some follow the Earth's magnetic field into space and come back as falling whistles.
Jupiter is a radio station: its storms can be heard on shortwave around 20 MHz.
The Earth hums at about 7.83 Hz, the Schumann resonance, kept going by lightning.
WWV in Colorado has been on the air since 1919 and tells the exact time on shortwave.
A Soviet-era shortwave station on 4625 kHz has buzzed almost nonstop since around the early 1980s. Nobody has officially said why.
SOS was chosen for its simple rhythm. It does not stand for anything.
The word broadcasting comes from farming: scattering seed by hand.
Voyager 1 transmits with about 23 watts, and we can still hear it from beyond the edge of the solar system.
Hedy Lamarr, film star, co-invented a frequency hopping system for radio in 1942.
Ham radio operators have bounced signals off the Moon since the 1950s. The echo takes about two and a half seconds.
There are ham radio operators on the International Space Station, and they do answer.
Radio telescopes discovered pulsars in 1967. The first one was nicknamed LGM-1, for little green men.
A crystal radio needs no battery. It runs on the power of the signal itself.
The first song broadcast to an audience is usually said to be from Christmas Eve, 1906, by Reginald Fessenden.
The first transistor radio in stores was the Regency TR-1, in 1954.
Mexican border blaster stations once used up to 500,000 watts or more to reach most of North America.
Radio Caroline began broadcasting from a ship off the English coast in 1964.
The BBC's shipping forecast has been read on the radio since the 1920s.
Morse code for the letter V is dot dot dot dash, like the opening of Beethoven's Fifth.
An FM signal mostly travels in a straight line, so it fades at about the horizon. Shortwave bounces off the sky.
Meteors leave trails that reflect radio. For a second or two, a distant FM station can pop in and vanish.
The strongest solar storms can light the aurora as far south as the tropics, and silence shortwave completely.
Vinyl records spin at 33 and a third turns a minute. The odd number comes from early film sound.
The cassette tape was introduced by Philips in 1963.
Heinrich Hertz first made and detected radio waves on purpose in the late 1880s. He thought they were of no practical use.
The Titanic's radio operators, Jack Phillips and Harold Bride, kept calling for help until the power was nearly gone.
Mayday comes from the French m'aidez: help me. A radio officer at Croydon airport near London thought of it in the early 1920s.
Pan-pan is the call one step below mayday: urgent, but nobody is in immediate danger.
Radio call signs in the US start with W mostly east of the Mississippi, and with K mostly west of it.
Reginald Fessenden sent a human voice by radio in 1900, over about a mile. He asked if it was snowing at the other end.
Orson Welles broadcast The War of the Worlds as a fake news bulletin on October 30, 1938.
The spelling alphabet, Alfa Bravo Charlie, was tested on speakers of many languages before it was adopted in 1956.
Alfa and Juliett are spelled that way on purpose, so that nobody has to guess how to say them.
In radio talk, 73 means best regards and 88 means love and kisses. Telegraph operators started it.
CQ is the call for anyone who can hear me. Ham radio operators have used it for more than a century.
A ship's emergency beacon calls satellites on 406 MHz.
GPS satellites whisper: by the time their signal reaches the ground it is far weaker than the noise around it.
Bluetooth is named after Harald Bluetooth, a Danish king of the tenth century.
The microwave oven was invented after a radar engineer, Percy Spencer, noticed that a candy bar in his pocket had melted.
The Arecibo message, sent in 1974, is on its way to a star cluster about 25,000 light years away.
Karl Jansky discovered radio waves from the middle of our galaxy in the early 1930s, while looking for static on phone calls.
Radio waves from a phone, a kitchen radio and a distant galaxy are the same thing as light, only longer.
A long wave can follow the curve of the Earth. That is how some stations cover a whole country from one mast.
During a total solar eclipse, distant AM stations can come in at midday as if it were dusk.
Sporadic E is a patch of sky that turns into a mirror for a few hours, and lets FM stations jump a thousand miles.
The first radio station with a regular schedule for the blind, the Minnesota Radio Talking Book, began in 1969.
Pilots of all countries use AM, not FM, to talk: when two people speak at once, you can still hear that there are two.
The number of a station on FM is its frequency: 100.1 means a hundred million swings a second, and a bit.
An AM wave can be longer than a football field. An FM wave is about ten feet long.
Foxhole radios of the Second World War used a razor blade and a pencil lead as the detector.
The transistor was invented at Bell Labs in December 1947.
Morse code was built around how often letters are used: E, the most common one in English, is a single dot.
The golden records aboard the two Voyagers carry greetings in 55 languages, whale song, and Chuck Berry.
A Voyager's radio message takes more than 20 hours to reach us, one way.
The Moon has no ionosphere to speak of, so a radio there would only reach as far as the eye can see.
Whistlers, sferics and tweeks are real names for the radio noises that lightning makes.
Pirate station Radio Nord sent from a ship in the Baltic Sea in the early 1960s.
The Beatles were first heard on BBC radio in March 1962.
Alan Freed helped make the words rock and roll famous on Cleveland radio in the early 1950s.""".split("\n")
WONDER = """Sound travels more than four times faster in water than in air.
Male humpback whales in one part of the ocean all sing the same song, and it changes a little every year.
A blue whale's call can carry for hundreds of miles under water.
Mantis shrimp have up to sixteen kinds of light receptors. We make do with three for color.
An octopus has three hearts and blue blood.
Honey keeps almost forever. Jars found in ancient Egyptian tombs were still good.
A day on Venus is longer than its year.
Saturn is so light for its size that it would float in water, if you had a bathtub big enough.
The footprints on the Moon will last for millions of years. There is no wind to sweep them away.
Neutron stars are so dense that a teaspoon of one would weigh about as much as a mountain.
Sunlight takes about eight minutes and twenty seconds to reach us.
The International Space Station goes around the Earth about sixteen times a day.
There are more trees on Earth than stars in the Milky Way, by most estimates.
Bananas are berries. Strawberries are not.
Wombats make droppings shaped like cubes.
Sea otters sometimes hold hands while they sleep, so they do not drift apart.
Crows remember human faces, and tell other crows about them.
Elephants can hear each other from miles away, with rumbles too low for our ears.
Bees tell each other where the flowers are by dancing.
Octopuses, cats and dogs all seem to dream.
A group of flamingos is called a flamboyance.
The heart of a hummingbird can beat more than a thousand times a minute.
The oldest known musical instruments are flutes made of bone, around 40,000 years old.
The piano was invented around 1700 by Bartolomeo Cristofori. Its full name was the harpsichord with soft and loud.
Middle C is about 262 swings a second. The A that orchestras tune to is usually 440.
Beethoven went on composing after he had lost nearly all of his hearing.
The longest concert in the world, John Cage's As Slow as Possible in Halberstadt, is planned to end in the year 2640.
A theremin is the only common instrument you play without touching it.
Dolly Parton wrote Jolene and I Will Always Love You around the same time in the early 1970s.
The song Happy Birthday was in copyright court until 2016.
The Eiffel Tower grows by several inches on hot summer days.
Oxford University is older than the Aztec Empire.
The shortest war in history, between Britain and Zanzibar in 1896, lasted less than an hour.
Cleopatra lived closer in time to the Moon landing than to the building of the Great Pyramid.
The Great Wall of China cannot be seen from the Moon.
Lightning is several times hotter than the surface of the Sun.
Snowflakes nearly always have six sides, because of the way water molecules hold hands.
The driest place on Earth is in Antarctica: some valleys there have seen almost no rain or snow for a very long time.
About half of the oxygen we breathe is made by tiny plants in the ocean.
A cloud can weigh more than a million pounds and still float.
Scotland's national animal is the unicorn.
Cats sleep around two thirds of their lives. They would like you to know it is hard work.
Most calico cats are girls, because the two fur colors sit on two X chromosomes.
A cat's purr can sit between about 25 and 150 swings a second: the bottom end of a double bass.""".split("\n")
HUSKY = """Siberian huskies were bred by the Chukchi people of northeastern Asia to pull sleds over long distances.
A husky's undercoat is so dense that snow can land on it without melting.
Huskies can have blue eyes, brown eyes, or one of each.
In 1925 teams of sled dogs relayed medicine nearly 700 miles to Nome, Alaska, in five and a half days.
Balto and Togo both ran in the 1925 serum run. Togo covered the longest and most dangerous stretch.
Huskies are talkers: they howl, warble and argue more often than they bark.
Sleeping huskies cover their noses with their tails to keep warm. It is called the Siberian swirl.
Every part of a dandelion can be eaten: the flower, the leaves and the root.
A dandelion seed can ride the wind for miles.
Dandelion flowers open with the sun in the morning and close at night.
Montana is called Big Sky Country, and has more cattle than people.
In January 1916 the temperature in Browning, Montana dropped 100 degrees Fahrenheit in 24 hours.
Snow is quiet because the air between the flakes soaks up sound.
A dog's sense of smell is at least ten thousand times better than ours.
Blue eyes in huskies come from a quirk near a gene called ALX4, found in 2018.
The Iditarod sled dog race in Alaska runs about 1,000 miles, from Anchorage to Nome.
Lead dogs learn gee for right and haw for left.
Balto has had a statue in New York's Central Park since December 1925.
Sled dogs in a team are named by position: lead, swing, team and, closest to the sled, wheel.
Siberian huskies came to Alaska in the early 1900s. People laughed at how small they were, until the races.
A husky howl carries a very long way, and other huskies regard it as an invitation.
Dogs have about 18 muscles that move each ear.
Dogs can learn well over a hundred words. A border collie named Chaser learned more than a thousand.
When a dog and its person look into each other's eyes, both get a little rush of oxytocin.
Dogs dream, and smaller dogs seem to dream more often than bigger ones.
A dog's nose print is as individual as a fingerprint.
Glacier National Park in Montana has a peak, Triple Divide, whose water can end up in three oceans.
Montana's Going-to-the-Sun Road crosses the Continental Divide at Logan Pass, 6,646 feet up.
Yellowstone, from 1872, is usually called the first national park in the world. A slice of it is in Montana.
Montana's state motto is Oro y Plata: gold and silver.
In January 1887 a rancher at Fort Keogh, Montana reported snowflakes 15 inches across. Nobody has topped that story since.
A dandelion's name comes from the French dent de lion, a lion's tooth.
The parachute of a dandelion seed makes a ring of air above it that nobody had seen in nature before 2018.""".split("\n")
LANDS = {
    "US": "The first commercial radio license in the US went to KDKA, Pittsburgh.", "CA": "Canada has more lakes than the rest of the world put together, by most counts.", "MX": "Mexico City sinks a little every year: it was built on a lake bed.",
    "BR": "Brazil borders every country in South America except Chile and Ecuador.", "AR": "Argentina made one of the world's first public entertainment broadcasts: an opera, in Buenos Aires, in 1920.",
    "CL": "Parts of Chile's Atacama Desert are among the driest places on Earth.", "PE": "Peru grows thousands of kinds of potatoes.", "CO": "Colombia has more kinds of birds than any other country.",
    "EC": "Ecuador is named after the equator.", "BO": "Bolivia's Salar de Uyuni is the largest salt flat in the world.", "UY": "Uruguay won the first football World Cup, in 1930.", "CU": "Radio Reloj in Cuba reads the news to the sound of a ticking clock.",
    "JM": "Jamaica sent its first bobsled team to the Winter Olympics in 1988.", "IS": "In Iceland the phone book is sorted by first name.", "NO": "In 2017 Norway became the first country to switch off its national FM networks.",
    "SE": "Sweden has more islands than any other country, by most counts: over 200,000.", "FI": "Finland has about three million saunas for five and a half million people.", "DK": "The Danish flag is the oldest national flag still in use.",
    "GB": "The BBC was founded in 1922.", "IE": "Ireland is one of the few countries with a musical instrument, the harp, as its emblem.", "FR": "The Eiffel Tower was saved from demolition because it made a good radio antenna.",
    "DE": "Germany has around 3,000 kinds of bread.", "NL": "About a quarter of the Netherlands lies below sea level.", "BE": "Belgium invented the saxophone. Thank Adolphe Sax.", "CH": "Switzerland has four national languages.",
    "AT": "Austria is where Mozart, Haydn and Schubert were born.", "IT": "Marconi, who made radio practical, was born in Bologna.", "ES": "Spain's national anthem has no official words.", "PT": "Portugal grows about half of the world's cork.",
    "GR": "Greece has around 6,000 islands and islets.", "PL": "The Warsaw radio mast was the tallest structure in the world until it fell in 1991.", "CZ": "The word robot comes from Czech.", "HU": "Budapest had a telephone newspaper, news and music by phone, in 1893.",
    "RO": "Timisoara, Romania, was among the first European cities with electric street lights.", "UA": "Ukraine is the largest country that lies entirely in Europe.", "RU": "Russia spans eleven time zones.", "TR": "Istanbul sits on two continents.",
    "EG": "Egypt's Voice of the Arabs was once heard across the whole Middle East.", "MA": "Fez, Morocco, has one of the oldest universities in the world.", "NG": "Nigeria has over 500 languages.", "GH": "Ghana's Lake Volta is one of the largest human-made lakes in the world.",
    "KE": "Kenya's runners train above 2,000 meters.", "ET": "Ethiopia's calendar runs about seven years behind ours.", "ZA": "South Africa has twelve official languages, counting sign language.", "TZ": "Kilimanjaro, in Tanzania, is the highest mountain in Africa.",
    "MG": "Most of the animals in Madagascar live nowhere else.", "IN": "India's All India Radio broadcasts in dozens of languages.", "PK": "Pakistan has five of the world's fourteen highest peaks, counting shared ones.", "NP": "Nepal's flag is the only national flag that is not a rectangle.",
    "BD": "Bangladesh is home to the largest river delta in the world.", "LK": "Radio Ceylon, in Sri Lanka, is one of the oldest radio stations in Asia.", "TH": "Bangkok's ceremonial name has over 160 letters.", "VN": "Vietnam has the largest known cave in the world, Son Doong.",
    "ID": "Indonesia has more than 17,000 islands.", "PH": "The Philippines was once called the texting capital of the world.", "MY": "Malaysia's rainforests are older than the Amazon.", "SG": "Singapore is one of the few city-states left.",
    "CN": "China uses a single time zone from one end to the other.", "MN": "Mongolia is one of the most thinly populated countries in the world.", "KR": "Koreans have their own alphabet, invented in the 1440s.", "JP": "Japan broadcasts morning exercises on the radio, and has since 1928.",
    "AU": "Australia's School of the Air has taught children by radio since 1951.", "NZ": "In New Zealand sheep outnumber people.", "FJ": "Fiji sits right beside the date line, so it is among the first to see tomorrow.", "AQ": "Antarctica had its own radio station, AFAN McMurdo.",
    "IL": "The Dead Sea shore is the lowest land on Earth.", "JO": "Petra, in Jordan, was carved straight into the rock.", "SA": "Saudi Arabia has no permanent rivers.", "IR": "Iran is one of the oldest homes of the windmill.", "GE": "Georgia has been making wine for about 8,000 years.",
    "GL": "Greenland has no roads between its towns.", "PA": "The sun rises over the Pacific and sets over the Atlantic from parts of Panama.", "CR": "Costa Rica has had no army since 1948.", "SN": "The Dakar Rally used to end in Senegal.", "ML": "Mali's Festival in the Desert was held near Timbuktu.",
}


def _place(world, s, stations):
    """Facts worked out on the spot."""
    out = []
    if s is None or s.lat is None:
        return out
    where = s.city or world.countries.get(s.cc, "")
    if s.city:
        c = next((k for k in world.by_name.get(s.city.lower(), ()) if k.cc == s.cc), None)
        if c and c.pop > 1000:
            out.append(f"About {c.pop:,} people live in {s.city}.")
    n = stations.get(s.cc, 0)
    if n > 1:
        out.append(f"There are {n:,} stations in the book from {world.countries.get(s.cc, 'here')}.")
    la, lo = -s.lat, (s.lon + 360) % 360 - 180
    cc = world.country_at(la, lo)
    out.append(f"Dig straight down from {where} and you come out {'in ' + world.countries.get(cc, 'somewhere') if cc else 'in the ocean'}, near {abs(la):.0f} {'N' if la >= 0 else 'S'}, {abs(lo):.0f} {'E' if lo >= 0 else 'W'}.")
    d = float(distance_km(s.lat, s.lon, 46.6, -112.0))
    if d > 300:
        out.append(f"The signal from {where} would need {d / 299.792:,.0f} thousandths of a second to reach Montana in a straight line. You blink in about 150.")
        out.append(f"A sled team making 100 miles a day would need {d * 0.6214 / 100:,.0f} days from {where} to Montana, not counting the oceans.")
    if d > 300:
        out.append(f"{where} is {d:,.0f} km ({d * 0.6214:,.0f} miles) from Helena, Montana.")
    out.append(f"{where} is moving at {1670 * math.cos(s.lat * RAD):,.0f} km/h right now, along with the rest of the Earth.")
    sl, so = sun_position()
    d = float(distance_km(s.lat, s.lon, sl, so))
    out.append(f"The sun is straight overhead {d:,.0f} km from {where} at this moment.")
    if s.cc in LANDS:
        out += [LANDS[s.cc]] * 2
    return out


class Reel:
    """Deals out one fact at a time and avoids repeating itself."""

    def __init__(self, world):
        self.world, self.now, self.until, self.seen, self.key, self.turn = world, "", 0.0, [], None, 0

    def get(self, t, station, stations, secs=16.0):
        key = station.uuid if station else None
        if t > self.until or key != self.key and t > self.until - secs + 3:
            fresh = key != self.key
            self.key, self.until = key, t + secs
            self.turn += 1
            pools = [_place(self.world, station, stations), RADIO, HUSKY]
            pool = pools[0] if pools[0] and (fresh or self.turn % 3 == 0) else HUSKY if self.turn % 5 == 0 else WONDER if self.turn % 2 else RADIO
            self.now = random.choice([f for f in pool if f not in self.seen] or pool)
            self.seen = (self.seen + [self.now])[-150:]
        return self.now
