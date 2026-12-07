/**
 * ALL UI strings, in one file, in uz / ru / en.
 * Slot and product names come from config/catalog, not from here.
 * Uzbek and Russian copy should be checked by a native speaker before launch.
 */
export const LANGUAGES = ['uz', 'ru', 'en'] as const
export type Lang = (typeof LANGUAGES)[number]

export const LANGUAGE_NAMES: Record<Lang, string> = {
  uz: "O'zbekcha",
  ru: 'Русский',
  en: 'English',
}

const strings = {
  // startup (once, when the kiosk page loads)
  'app.starting': { uz: 'Tayyorlanmoqda', ru: 'Подготовка', en: 'Getting ready' },

  // attract
  'attract.title': { uz: "O'zingizda kiyib ko'ring", ru: 'Примерьте на себе', en: 'See it on you' },
  'attract.subtitle': {
    uz: 'Kiyimni tanlang, suratga tushing va natijani telefoningizga oling',
    ru: 'Выберите образ, сделайте фото и заберите результат на телефон',
    en: 'Pick an outfit, take a photo and get the result on your phone',
  },
  'attract.tagline': { uz: 'Virtual kiyinish xonasi', ru: 'Виртуальная примерочная', en: 'Virtual fitting room' },
  'attract.cta': { uz: 'Boshlash uchun bosing', ru: 'Нажмите, чтобы начать', en: 'Tap to start' },

  // sections
  'section.men': { uz: 'Erkaklar', ru: 'Мужское', en: 'Men' },
  'section.women': { uz: 'Ayollar', ru: 'Женское', en: 'Women' },

  // catalog + tray
  'tray.title': { uz: 'Sizning obrazingiz', ru: 'Ваш образ', en: 'Your outfit' },
  'tray.empty': { uz: "Hali hech narsa tanlanmagan", ru: 'Пока ничего не выбрано', en: 'Nothing selected yet' },
  'tray.remove': { uz: "Olib tashlash", ru: 'Убрать', en: 'Remove' },
  'tray.count': { uz: '{n} / {max} ta', ru: '{n} / {max}', en: '{n} of {max}' },
  'catalog.add': { uz: "Qo'shish", ru: 'Добавить', en: 'Add' },
  'catalog.added': { uz: "Qo'shildi", ru: 'Добавлено', en: 'Added' },
  'catalog.title': { uz: 'Kiyim tanlang', ru: 'Выберите вещи', en: 'Choose your items' },
  'catalog.tapHint': {
    uz: "Qo'shish yoki olib tashlash uchun bosing",
    ru: 'Нажмите, чтобы добавить или убрать',
    en: 'Tap an item to add or remove it',
  },
  'price.currency': { uz: "so'm", ru: 'сум', en: 'UZS' },
  'catalog.tryOn': { uz: "Kiyib ko'rish", ru: 'Примерить', en: 'Try it on' },

  // notices from the slot rules (codes come from the backend)
  'notice.replaced_conflict': {
    uz: '{slot} tanlandi - mos kelmaydigan kiyim olib tashlandi',
    ru: 'Выбрано: {slot} - несовместимые вещи убраны',
    en: '{slot} selected - items that cannot be combined were removed',
  },
  'notice.replaced_same_slot': {
    uz: '{slot}: oldingi tanlov almashtirildi',
    ru: '{slot}: прежний выбор заменён',
    en: '{slot}: previous choice replaced',
  },
  'notice.slot_full': {
    uz: "{slot}: ko'pi bilan {max} ta",
    ru: '{slot}: не больше {max}',
    en: '{slot}: at most {max}',
  },
  'notice.outfit_full': {
    uz: "Ko'pi bilan {max} ta buyum tanlash mumkin",
    ru: 'Можно выбрать не больше {max} вещей',
    en: 'You can choose up to {max} items',
  },

  // camera
  'camera.title': { uz: "Kamera oldida turing", ru: 'Встаньте перед камерой', en: 'Stand in front of the camera' },
  // one hint at a time: the first rule that fails (lib/framing.ts)
  'camera.hint.person': {
    uz: 'Kamera oldiga turing',
    ru: 'Встаньте перед камерой',
    en: 'Step in front of the camera',
  },
  'camera.hint.onePerson': {
    uz: "Kadrda faqat bir kishi bo'lsin",
    ru: 'В кадре должен быть только один человек',
    en: 'Only one person in the frame, please',
  },
  'camera.hint.face': { uz: 'Kameraga qarang', ru: 'Посмотрите в камеру', en: 'Face the camera' },
  'camera.hint.head': {
    uz: "Orqaga yuring: boshingiz to'liq ko'rinsin",
    ru: 'Отойдите назад, чтобы была видна вся голова',
    en: 'Step back so your whole head is visible',
  },
  'camera.hint.centre': { uz: "O'rtaroqqa o'ting", ru: 'Встаньте ближе к центру', en: 'Move toward the middle' },
  'camera.hint.hips': {
    uz: "Orqaga yuring: belingizgacha ko'rinsin",
    ru: 'Отойдите назад: нужно видеть вас до пояса',
    en: 'Step back so we can see you down to your hips',
  },
  'camera.hint.ankles': {
    uz: "Orqaga yuring: to'pig'ingizgacha ko'rinsin",
    ru: 'Отойдите назад: нужно видеть вас до щиколоток',
    en: 'Step back so we can see you down to your ankles',
  },
  'camera.hint.feet': {
    uz: "Orqaga yuring: oyoq kiyimingiz ko'rinsin",
    ru: 'Отойдите назад: нужно видеть вашу обувь',
    en: 'Step back so we can see your shoes',
  },
  'camera.hint.ok': { uz: "Zo'r! Shunday turing", ru: 'Отлично! Не двигайтесь', en: 'Great! Hold still' },
  'camera.hint.autoStart': {
    uz: "Zo'r! Shunday turing, hozir suratga olamiz",
    ru: 'Отлично! Не двигайтесь, сейчас снимем',
    en: 'Great! Hold still, the photo starts in a moment',
  },
  'camera.hint.loading': { uz: 'Kamera tayyorlanmoqda', ru: 'Готовим камеру', en: 'Getting the camera ready' },
  'camera.retake': {
    uz: "Yaxshi chiqmadi. Ramkada turing va qayta urinib ko'ring",
    ru: 'Не получилось. Встаньте в рамку и попробуйте ещё раз',
    en: 'That did not work. Stand inside the outline and try again',
  },
  'camera.getReady': { uz: 'Tayyorlaning', ru: 'Приготовьтесь', en: 'Get ready' },
  'camera.unavailable': {
    uz: 'Kamera ishlamayapti. Xodimga murojaat qiling.',
    ru: 'Камера недоступна. Обратитесь к сотруднику.',
    en: 'The camera is not available. Please ask a staff member.',
  },
  'camera.testPhoto': { uz: 'Test surati: {name}', ru: 'Тестовое фото: {name}', en: 'Test photo: {name}' },
  'camera.testNote': {
    uz: 'Faqat test rejimi (MockEngine)',
    ru: 'Только в тестовом режиме (MockEngine)',
    en: 'Test mode only (MockEngine)',
  },
  'camera.shoot': { uz: 'Suratga olish', ru: 'Сделать фото', en: 'Take photo' },

  // generating
  'generating.title': { uz: 'Obrazingiz tayyorlanmoqda', ru: 'Создаём ваш образ', en: 'Creating your look' },
  'generating.step.send': { uz: 'Surat yuborilmoqda', ru: 'Отправляем фото', en: 'Sending your photo' },
  'generating.step.create': { uz: 'Obraz yaratilmoqda', ru: 'Создаём образ', en: 'Creating your look' },
  'generating.step.finish': { uz: 'Deyarli tayyor', ru: 'Почти готово', en: 'Almost done' },
  'generating.subtitle': { uz: 'Bir necha soniya kuting', ru: 'Это займёт несколько секунд', en: 'This takes a few seconds' },

  // result
  'result.title': { uz: 'Mana sizning obrazingiz', ru: 'Ваш образ готов', en: 'Here is your look' },
  'result.qr': {
    uz: 'Rasmni olish uchun QR kodni telefoningiz bilan skanerlang',
    ru: 'Отсканируйте QR-код телефоном, чтобы скачать фото',
    en: 'Scan the QR code with your phone to download the image',
  },
  'result.expires': { uz: 'Havola 24 soat ishlaydi', ru: 'Ссылка действует 24 часа', en: 'The link works for 24 hours' },
  'result.another': { uz: "Boshqa obrazni sinash", ru: 'Примерить другой образ', en: 'Try another outfit' },
  'result.finish': { uz: 'Tugatish', ru: 'Завершить', en: 'Finish' },

  // download page (visitor's phone, opened from the QR code)
  'download.title': { uz: 'Sizning obrazingiz', ru: 'Ваш образ', en: 'Your look' },
  'download.save': { uz: 'Rasmni yuklab olish', ru: 'Скачать фото', en: 'Download photo' },
  'download.share': { uz: 'Ulashish', ru: 'Поделиться', en: 'Share' },
  'download.until': {
    uz: '{time} gacha mavjud',
    ru: 'Доступно до {time}',
    en: 'Available until {time}',
  },
  'download.privacy': {
    uz: "Kamerada olingan suratingiz bu rasm yaratilgandan so'ng darhol o'chirildi. Bu rasm 24 soatdan keyin avtomatik o'chiriladi.",
    ru: 'Ваше фото с камеры удалено сразу после создания этого изображения. Само изображение удалится автоматически через 24 часа.',
    en: 'Your camera photo was deleted right after this image was made. This image is deleted automatically after 24 hours.',
  },
  'download.delete': { uz: "Hozir o'chirish", ru: 'Удалить сейчас', en: 'Delete now' },
  'download.deleteConfirm': {
    uz: "O'chirish uchun yana bir marta bosing",
    ru: 'Нажмите ещё раз, чтобы удалить',
    en: 'Tap again to delete',
  },
  'download.deleted': { uz: "Rasm o'chirildi", ru: 'Изображение удалено', en: 'The image has been deleted' },
  'download.expiredTitle': {
    uz: 'Havola muddati tugagan',
    ru: 'Срок действия ссылки истёк',
    en: 'This link has expired',
  },
  'download.expiredBody': {
    uz: "Rasmlar 24 soatdan keyin o'chiriladi. Do'konga kelib, yana kiyib ko'ring!",
    ru: 'Изображения удаляются через 24 часа. Приходите в магазин и примерьте снова!',
    en: 'Images are deleted after 24 hours. Come back to the store to try on again!',
  },
  'download.loading': { uz: 'Yuklanmoqda', ru: 'Загрузка', en: 'Loading' },

  // errors
  'error.title': { uz: 'Nimadir xato ketdi', ru: 'Что-то пошло не так', en: 'Something went wrong' },
  'error.retry': { uz: "Qayta urinish", ru: 'Повторить', en: 'Try again' },
  'error.body': {
    uz: "Rasm yaratilmadi. Yana bir bor urinib ko'ring.",
    ru: 'Не удалось создать изображение. Попробуйте ещё раз.',
    en: 'We could not create your image. Please try again.',
  },
  'error.busy': {
    uz: "Bugungi limit tugadi. Xodimga murojaat qiling.",
    ru: 'Дневной лимит исчерпан. Обратитесь к сотруднику.',
    en: 'Today’s limit is reached. Please ask a staff member.',
  },
  // hosted: a screen opened without its device link (or with an old key)
  'setup.title': { uz: 'Bu ekran sozlanmagan', ru: 'Этот экран не настроен', en: 'This screen is not set up' },
  'setup.body': {
    uz: "Kioskni qurilma havolasi bilan bir marta oching: /?device=…&key=…. Administratorga murojaat qiling.",
    ru: 'Откройте киоск один раз по ссылке устройства: /?device=…&key=…. Обратитесь к администратору.',
    en: 'Open the kiosk once with its device link: /?device=…&key=…. Please ask the administrator.',
  },
  'offline.title': { uz: "Internet aloqasi yo'q", ru: 'Нет подключения к интернету', en: 'No internet connection' },
  'offline.body': {
    uz: "Aloqa tiklanishi bilan davom etamiz",
    ru: 'Продолжим, как только связь восстановится',
    en: 'We will continue as soon as the connection is back',
  },

  // common
  // ads (hosted): the screen when the playlist is empty
  'ads.stand': { uz: "Kiyib ko'rish uchun shu yerda turing", ru: 'Встаньте здесь, чтобы примерить', en: 'Stand here to try on' },
  'ads.touch': { uz: 'yoki ekranga teging', ru: 'или коснитесь экрана', en: 'or touch the screen' },

  'idle.title': { uz: 'Hali shu yerdamisiz?', ru: 'Вы ещё здесь?', en: 'Are you still there?' },
  'idle.body': {
    uz: '{s} soniyadan keyin boshiga qaytamiz',
    ru: 'Через {s} с. вернёмся в начало',
    en: 'Starting over in {s} seconds',
  },
  'idle.continue': { uz: 'Davom etish', ru: 'Продолжить', en: 'Continue' },
  // hidden settings screen (staff only: hold the top-left corner of the start screen for 3 s)
  'settings.title': { uz: 'Sozlamalar', ru: 'Настройки', en: 'Settings' },
  'settings.camera': { uz: 'Kamera', ru: 'Камера', en: 'Camera' },
  'settings.rotation': { uz: 'Burilish', ru: 'Поворот', en: 'Rotation' },
  'settings.mirror': { uz: "Ko'zgu ko'rinishi", ru: 'Зеркальный предпросмотр', en: 'Mirror preview' },
  'settings.adMode': { uz: "Reklama rejimi (hech kim yo'q paytda)", ru: 'Режим рекламы (когда никого нет)', en: 'Ad mode (when nobody is there)' },
  'settings.debug': { uz: 'Diagnostika qatlami', ru: 'Отладочный слой', en: 'Debug overlay' },
  'settings.on': { uz: 'Yoq', ru: 'Вкл', en: 'On' },
  'settings.off': { uz: "O'chiq", ru: 'Выкл', en: 'Off' },
  'settings.save': { uz: 'Saqlash', ru: 'Сохранить', en: 'Save' },
  'settings.saved': { uz: 'Saqlandi', ru: 'Сохранено', en: 'Saved' },
  'settings.saveFailed': { uz: "Saqlab bo'lmadi", ru: 'Не удалось сохранить', en: 'Could not save' },
  'settings.resolution': { uz: 'Tasvir: {w}×{h}', ru: 'Изображение: {w}×{h}', en: 'Picture: {w}×{h}' },
  'settings.fov': { uz: "Ko'rish burchagini o'lchash", ru: 'Измерить угол обзора', en: 'Measure the field of view' },
  'settings.fovHow': {
    uz: "To'liq bo'yingiz bilan kamera oldida turing. Bo'yingizni va kameragacha masofani kiriting.",
    ru: 'Встаньте перед камерой в полный рост. Укажите свой рост и расстояние до камеры.',
    en: 'Stand in front of the camera, whole body in view. Set your height and your distance to the camera.',
  },
  'settings.height': { uz: "Bo'y", ru: 'Рост', en: 'Height' },
  'settings.distance': { uz: 'Masofa', ru: 'Расстояние', en: 'Distance' },
  'settings.fovResult': {
    uz: "Vertikal ko'rish burchagi: {deg}°. To'liq bo'y (1,80 m) uchun masofa: {d} m",
    ru: 'Вертикальный угол обзора: {deg}°. Расстояние для съёмки в полный рост (1,80 м): {d} м',
    en: 'Vertical field of view: {deg}°. Distance for a full-body shot (1.80 m): {d} m',
  },
  'settings.fovWaiting': {
    uz: "Butun gavdangiz (boshdan tovongacha) kadrda ko'rinishi kerak",
    ru: 'Нужно, чтобы вы были видны целиком, от головы до пяток',
    en: 'Your whole body (head to heels) must be in view',
  },
  'common.next': { uz: 'Davom etish', ru: 'Далее', en: 'Continue' },
  'common.back': { uz: 'Orqaga', ru: 'Назад', en: 'Back' },
} as const satisfies Record<string, Record<Lang, string>>

export type StringKey = keyof typeof strings

/** t('tray.count', 'en', { n: 2, max: 6 }) -> "2 of 6" */
export function t(key: StringKey, lang: Lang, params: Record<string, string | number> = {}): string {
  return strings[key][lang].replace(/\{(\w+)\}/g, (_, k: string) => String(params[k] ?? `{${k}}`))
}
