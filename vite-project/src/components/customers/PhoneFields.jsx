import { useState } from 'react';
import { ActionIcon, Anchor, Group, Menu, Stack, Text, TextInput, Tooltip } from '@mantine/core';
import { IconAddressBook, IconBrandWhatsapp } from '@tabler/icons-react';
import { contactButtonMode, pastedNumber, pickContactNumbers } from '../../utils/contacts';
import { autoFocusOnLaptop } from '../../utils/focus';

const WHATSAPP_GREEN = '#25D366';

/**
 * The one phone section used by every customer form (MR phone form, Admin
 * Add / Edit customer, Add invoice):
 *
 *   Phone      [98765 43210         👤 ] (WA)    👤 = from contacts (phones only)
 *   Alternate  [080-12345678     Clear ] (WA)     or  "+ Add alternate number"
 *   10-digit mobile, or landline with area code. Green = on WhatsApp.
 *
 * value: { phone, alternate_phone, whatsapp_on }   ('' | 'main' | 'alternate')
 * onChange(next): called with the whole updated value.
 * requiredMain: show the main number as required (it can't be removed).
 * autoFocus: focus the main number when the form opens.
 */
export default function PhoneFields({ value, onChange, requiredMain = false, autoFocus = false }) {
  const { phone = '', alternate_phone: alternate = '', whatsapp_on: whatsappOn = '' } = value;
  // The alternate box stays hidden until there is one or the user asks for it.
  const [showAlternate, setShowAlternate] = useState(Boolean(alternate));
  const set = (patch) => onChange({ ...value, ...patch });
  const toggle = (which) => set({ whatsapp_on: whatsappOn === which ? '' : which });

  return (
    <Stack gap={8}>
      <NumberRow
        label="Phone"
        required={requiredMain}
        placeholder="98765 43210 or 080-12345678"
        number={phone}
        onNumber={(next) => set({ phone: next })}
        whatsapp={whatsappOn === 'main'}
        onWhatsapp={() => toggle('main')}
        autoFocus={autoFocus}
      />
      {showAlternate ? (
        <NumberRow
          label="Alternate"
          placeholder="Optional"
          number={alternate}
          onNumber={(next) => set({ alternate_phone: next })}
          whatsapp={whatsappOn === 'alternate'}
          onWhatsapp={() => toggle('alternate')}
          onClear={() => { set({ alternate_phone: '', whatsapp_on: whatsappOn === 'alternate' ? '' : whatsappOn }); setShowAlternate(false); }}
          autoFocus={!alternate}
        />
      ) : (
        <Anchor component="button" type="button" size="sm" c="green.7" onClick={() => setShowAlternate(true)} style={{ alignSelf: 'flex-start' }}>
          + Add alternate number
        </Anchor>
      )}
      <Text size="xs" c="dimmed">10-digit mobile, or landline with area code. Green = on WhatsApp.</Text>
    </Stack>
  );
}

function NumberRow({ label, required, placeholder, number, onNumber, whatsapp, onWhatsapp, onClear, autoFocus }) {
  const filled = Boolean(number.trim());
  const mode = contactButtonMode();     // 'pick' (Android), 'paste' (iPhone), null (laptop)
  const [choices, setChoices] = useState([]);   // a picked contact with more than one number
  const [hint, setHint] = useState('');
  const fromContacts = async () => {
    setHint('');
    try {
      if (mode === 'pick') {
        const numbers = await pickContactNumbers();
        if (numbers.length === 1) onNumber(numbers[0]);
        else if (numbers.length > 1) setChoices(numbers);
      } else {
        const n = await pastedNumber();
        if (n) onNumber(n); else setHint('Copy a number in Contacts first, then tap here.');
      }
    } catch {
      if (mode === 'paste') setHint('Copy a number in Contacts first, then tap here.');
    }
  };
  const contactIcon = mode && (
    <Menu opened={choices.length > 1} onChange={(open) => { if (!open) setChoices([]); }} position="bottom-end" shadow="md" withinPortal>
      <Menu.Target>
        <ActionIcon variant="subtle" color="gray" size={30} onClick={fromContacts}
          aria-label={mode === 'pick' ? `Pick ${label.toLowerCase()} number from contacts` : `Paste ${label.toLowerCase()} number from Contacts`}>
          <IconAddressBook size={19} />
        </ActionIcon>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>Which number?</Menu.Label>
        {choices.map((n) => <Menu.Item key={n} onClick={() => { onNumber(n); setChoices([]); }}>{n}</Menu.Item>)}
      </Menu.Dropdown>
    </Menu>
  );
  const clear = onClear && <Anchor component="button" type="button" size="xs" c="dimmed" onClick={onClear} aria-label={`Remove ${label.toLowerCase()} number`}>Clear</Anchor>;
  return (
    <Group gap={8} align="flex-end" wrap="nowrap">
      <TextInput
        style={{ flex: 1 }}
        label={label}
        required={required}
        placeholder={placeholder}
        type="tel"
        inputMode="tel"
        autoComplete="off"
        value={number}
        onChange={(event) => onNumber(event.currentTarget.value)}
        data-autofocus={autoFocus ? autoFocusOnLaptop() : undefined}
        // Contacts icon on the right (phones), then Clear for the alternate number.
        rightSection={(contactIcon || clear) ? <Group gap={4} wrap="nowrap">{contactIcon}{clear}</Group> : null}
        rightSectionWidth={(contactIcon ? 36 : 0) + (clear ? 44 : 0) || undefined}
        rightSectionPointerEvents="all"
        description={hint || undefined}
      />
      <Tooltip label={!filled ? 'Enter the number first' : whatsapp ? 'On WhatsApp (tap to remove)' : 'Mark as on WhatsApp'} withArrow>
        <ActionIcon
          size={36}
          radius="md"
          variant={whatsapp && filled ? 'filled' : 'default'}
          color={WHATSAPP_GREEN}
          disabled={!filled}
          onClick={onWhatsapp}
          aria-pressed={whatsapp && filled}
          aria-label={`${label} is on WhatsApp`}
          style={!(whatsapp && filled) ? { color: filled ? 'var(--app-muted)' : undefined } : undefined}
        >
          <IconBrandWhatsapp size={20} />
        </ActionIcon>
      </Tooltip>
    </Group>
  );
}

