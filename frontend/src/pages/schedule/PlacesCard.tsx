import { MapPin, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";

import { useCreatePlace, useDeletePlace } from "@/api/schedule";
import type { PlaceOut } from "@/api/types";
import { EmptyState, FormError } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";

export function PlacesCard({
  places,
  studentId,
  canManage,
}: {
  places: PlaceOut[];
  studentId: string | undefined;
  canManage: boolean;
}) {
  const create = useCreatePlace(studentId);
  const remove = useDeletePlace();
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [nameError, setNameError] = useState<string | null>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) return setNameError("Введите название.");
    setNameError(null);
    create.mutate(
      { name: name.trim(), address: address.trim() || null },
      {
        onSuccess: () => {
          setName("");
          setAddress("");
        },
      },
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Места</CardTitle>
        <CardDescription>
          Корпуса, общежитие, дом. Место можно указать у пары или у всего
          источника — по нему позже будет считаться дорога до очных занятий.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <FormError error={remove.error} />
        {places.length === 0 ? (
          <EmptyState>Мест пока нет.</EmptyState>
        ) : (
          <ul className="flex flex-col gap-2">
            {places.map((place) => (
              <li
                key={place.id}
                className="flex items-center gap-3 rounded-xl border border-ink/10 px-4 py-3"
              >
                <MapPin aria-hidden="true" className="size-4 text-brand-500" />
                <div className="flex min-w-0 flex-1 flex-col">
                  <span className="font-bold">{place.name}</span>
                  {place.address ? (
                    <span className="truncate text-sm text-ink-muted">
                      {place.address}
                    </span>
                  ) : null}
                </div>
                {canManage ? (
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Удалить место «${place.name}»`}
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(place.id)}
                  >
                    <Trash2 aria-hidden="true" />
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {canManage ? (
          <form
            onSubmit={submit}
            noValidate
            className="grid gap-3 sm:grid-cols-[1fr_1.5fr_auto] sm:items-end"
          >
            <Field label="Название места" error={nameError}>
              <Input
                value={name}
                placeholder="Главный корпус"
                onChange={(event) => setName(event.target.value)}
              />
            </Field>
            <Field label="Адрес">
              <Input
                value={address}
                placeholder="необязательно"
                onChange={(event) => setAddress(event.target.value)}
              />
            </Field>
            <Button type="submit" variant="outline" disabled={create.isPending}>
              Добавить
            </Button>
            <div className="sm:col-span-3">
              <FormError error={create.error} />
            </div>
          </form>
        ) : null}
      </CardContent>
    </Card>
  );
}
