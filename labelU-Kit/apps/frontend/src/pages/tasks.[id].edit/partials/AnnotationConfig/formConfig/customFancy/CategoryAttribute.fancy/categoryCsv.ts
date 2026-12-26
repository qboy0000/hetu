import Papa from 'papaparse';

export const csvHeaders = {
  categories: ['categoryKey', 'categoryValue', 'optionKey', 'optionValue'],
  options: ['key', 'value'],
};

export type CsvMode = keyof typeof csvHeaders;

interface Option {
  key: string;
  value: string;
}

interface Category extends Option {
  type: 'enum';
  required: true;
  options: Option[];
}

export function parseCategoryCsv(text: string, mode: CsvMode, existing: string[]) {
  const { data, errors } = Papa.parse<string[]>(text, {
    delimiter: ',',
    skipEmptyLines: true,
    transform: (cell) => cell.trim(),
  });
  const header = csvHeaders[mode];
  if (errors.length || text.includes('\uFFFD')) {
    throw new Error('invalidCsv');
  }
  if (data[0]?.length === header.length && header.every((key, i) => data[0][i] === key)) {
    data.shift();
  }
  if (!data.length || data.some((row) => row.length !== header.length || row.some((cell) => !cell))) {
    throw new Error('invalidCsv');
  }

  const used = new Set(existing);
  const groups = new Map<string, { category: Category; values: Set<string> }>();
  const options: Option[] = [];
  for (const [key, value, optionKey, optionValue] of data) {
    if (used.has(value)) {
      throw new Error('duplicatedValueNotAllowed');
    }
    if (mode === 'options') {
      options.push({ key, value });
      used.add(value);
      continue;
    }

    let group = groups.get(value);
    if (!group) {
      group = {
        category: { key, value, type: 'enum', required: true, options: [] },
        values: new Set(),
      };
      groups.set(value, group);
    }
    if (group.category.key !== key || group.values.has(optionValue)) {
      throw new Error('duplicatedValueNotAllowed');
    }
    group.category.options.push({ key: optionKey, value: optionValue });
    group.values.add(optionValue);
  }
  return { categories: Array.from(groups.values(), (group) => group.category), options };
}
