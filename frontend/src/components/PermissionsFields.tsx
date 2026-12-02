import type { GuardianPermissions } from "@/api/types";
import { Checkbox } from "@/components/ui/checkbox";
import { PERMISSION_KEYS, PERMISSION_LABELS } from "@/lib/permissions";

type Props = {
  value: GuardianPermissions;
  onChange: (value: GuardianPermissions) => void;
  disabled?: boolean;
  legend?: string;
};

/** What a parent may see: the four checkboxes of a guardian link. */
export function PermissionsFields({
  value,
  onChange,
  disabled,
  legend = "Что видит родитель",
}: Props) {
  return (
    <fieldset className="flex flex-col gap-2" disabled={disabled}>
      <legend className="mb-1 text-sm font-bold">{legend}</legend>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {PERMISSION_KEYS.map((key) => (
          <Checkbox
            key={key}
            label={PERMISSION_LABELS[key]}
            checked={value[key] ?? true}
            onChange={(event) =>
              onChange({ ...value, [key]: event.currentTarget.checked })
            }
          />
        ))}
      </div>
    </fieldset>
  );
}
